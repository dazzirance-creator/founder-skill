import os
import shutil
import tempfile
import unittest

from _load import load

scan = load("anti-clone", "clone_check")

# Built at run time so this file never contains a key-shaped string itself.
FAKE_KEY = "sk_" + "live_" + "A" * 24


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def statuses(results):
    return {r["id"]: r["status"] for r in results}


class Scanner(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_leaks_are_flagged_and_the_secret_is_never_printed(self):
        write(self.root, "src/App.tsx", "const k = '%s';\nconsole.log('hi');\n" % FAKE_KEY)
        write(self.root, "src/config.ts", "export const x = { productionBrowserSourceMaps: true };\n")
        write(self.root, "dist/assets/app.js.map", "{}")
        write(self.root, "api/chat.ts", "export async function POST(req) { return Response.json({ ok: 1 }); }\n")
        results = scan.check_all(self.root)
        st = statuses(results)
        self.assertEqual(st[4], "FAIL")   # a secret key in shipped code
        self.assertEqual(st[5], "FAIL")   # maps in build output and map config
        self.assertEqual(st[6], "REVIEW")  # route with no sign-in check
        self.assertEqual(st[7], "FAIL")   # no rate limiting in server code
        self.assertEqual(st[10], "REVIEW")  # console.log in shipped code
        self.assertEqual(st[12], "FAIL")  # no terms
        self.assertEqual(st[13], "FAIL")  # no copyright notice
        self.assertEqual(st[14], "FAIL")  # not a git repository
        report = scan.render(self.root, results)
        self.assertNotIn(FAKE_KEY, report)

    def test_env_files_are_never_read(self):
        write(self.root, ".env.local", "NEXT_PUBLIC_API_SECRET=%s\n" % FAKE_KEY)
        results = scan.check_all(self.root)
        self.assertEqual(statuses(results)[4], "PASS")

    def test_protected_routes_terms_and_copyright_pass(self):
        write(self.root, "src/app/api/items/route.ts",
              "import { getServerSession } from 'next-auth';\n"
              "import { ratelimit } from './limits';\n"
              "export async function GET() {\n"
              "  const rows = await db.select().from(items).limit(25);\n"
              "  return Response.json(rows);\n"
              "}\n")
        write(self.root, "src/limits.ts", "export const ratelimit = rateLimit({ max: 30 });\n")
        write(self.root, "src/pages/terms.tsx", "<h1>Terms of Service</h1>\n")
        write(self.root, "src/footer.tsx", "<p>(c) 2026 Example Ltd</p>\n")
        st = statuses(scan.check_all(self.root))
        self.assertEqual(st[6], "PASS")
        self.assertEqual(st[7], "PASS")
        self.assertEqual(st[8], "PASS")
        self.assertEqual(st[12], "PASS")
        self.assertEqual(st[13], "PASS")

    def test_manual_points_stay_manual(self):
        st = statuses(scan.check_all(self.root))
        self.assertEqual(st[1], "MANUAL")
        self.assertEqual(st[15], "MANUAL")


if __name__ == "__main__":
    unittest.main()
