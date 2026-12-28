#!/usr/bin/env python3
"""Anti-clone scanner for the 15-point checklist in SKILL.md.

Standard library only, no network. It reads the app's files and, when they
exist, its build output. It prints where it found something, never the
matched text, so a secret does not end up in the report.

    python3 clone_check.py <repo> [--out scan.md] [--json scan.json]

Each point is PASS, FAIL, REVIEW (a person reads the hits) or MANUAL (the
scanner cannot see it). These are heuristics: PASS means nothing was found,
not that the control is right. Read the hits before you trust a result.
"""

import argparse
import json
import os
import re
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "vendor", "anti-clone"}
BUILD_DIRS = {"dist", "build", "out", ".next", "public"}
SERVER_MARKS = ("/api/", "/server/", "/backend/", "/functions/", "/routes/", "/convex/")
TEXT_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".html", ".css",
            ".json", ".md", ".txt", ".py", ".go", ".rb", ".php", ".yml", ".yaml", ".toml", ""}
SHIP_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".html", ".css", ".json"}
CODE_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".go", ".rb", ".php"}

KEY_PATTERNS = [
    ("live payment secret key", r"sk_live_[0-9A-Za-z]{16,}"),
    ("AI or API secret key", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),
    ("AWS access key id", r"\bAKIA[0-9A-Z]{16}\b"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    ("Slack token", r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    ("private key block", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    ("database service role key", r"service_role"),
]
PUBLIC_SECRET_ENV = (r"\b(?:NEXT_PUBLIC_|VITE_|REACT_APP_|EXPO_PUBLIC_)[A-Z0-9_]*"
                     r"(?:SECRET|PRIVATE|SERVICE_ROLE|API_KEY|TOKEN|PASSWORD)[A-Z0-9_]*")
PROMPT_RE = r"(?i)system_?prompt|\bsystem\s*:\s*[`'\"]|\byou are (?:a|an|the)\b"
PLAN_RE = r"(?i)\b(?:is_?pro|is_?paid|is_?premium|has_?access|subscription_?status)\b|plan\s*===?\s*['\"](?:pro|paid|premium)"
UNRELEASED_RE = r"(?i)\b(?:admin|beta|unreleased|internal|experimental|coming soon)\b|feature_?flag"
DOCS_RE = r"(?i)swagger|openapi|api-docs|redoc"
DEBUG_RE = r"console\.(?:log|debug|trace)\(|\bdebugger\b"
MAP_CONFIG_RE = (r"productionBrowserSourceMaps\s*:\s*true|sourcemap\s*:\s*(?:true|['\"](?:hidden|inline)['\"])"
                 r"|GENERATE_SOURCEMAP\s*=\s*true|build\.sourcemap\s*=\s*true")
HANDLER_RE = (r"export\s+(?:async\s+)?function\s+(?:GET|POST|PUT|PATCH|DELETE)\b|export default|"
              r"\b(?:app|router)\.(?:get|post|put|patch|delete)\(|NextResponse|\bres\.(?:json|send|status)\(")
AUTH_RE = (r"getServerSession|getSession|getUser\(|getCurrentUser|currentUser\(|requireAuth|requireUser|"
           r"verifyToken|verifyJwt|jwt\.verify|authenticate|Authorization|req\.user|\bauth\(|"
           r"supabase\.auth|cookies\(\)|clerk")
RATE_RE = r"(?i)rate[-_ ]?limit|throttle|upstash|express-rate|too many requests|\b429\b"
QUERY_RE = r"\.select\(|\.findMany\(|\.findAll\(|\.from\(|\.query\(|\bSELECT\s"
CAP_RE = (r"\.limit\(|\blimit\s*[:=]|\btake\s*:|\bLIMIT\s+\d+|\.range\(|per_page|page_size|pageSize|"
          r"max_rows|\.slice\(0,\s*\d+")
TERMS_RE = r"(?i)terms of (?:service|use)|terms-of-(?:service|use)|terms and conditions"
COPY_RE = r"©|(?i:copyright)|\(c\)\s*\d{4}"

POINTS = [
    "Business logic on the server",
    "Paid checks on the server",
    "AI prompts on the server",
    "No keys in the front end",
    "Source maps off",
    "Sign-in on every API route",
    "Rate limits",
    "Row caps",
    "Nothing unreleased in the shipped code",
    "No console logs or debug code shipped",
    "Internal API docs not published",
    "Terms of service",
    "Copyright notice on site and code",
    "Dated commits as proof",
    "Trademark searched",
]


def ext(rel):
    return os.path.splitext(rel)[1].lower()


def is_build(rel):
    return rel.split("/", 1)[0] in BUILD_DIRS


def is_server(rel):
    p = "/" + rel + "/"
    return any(mark in p for mark in SERVER_MARKS)


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def hits(files, regex):
    """Return 'file:line' locations of lines matching regex. The text is never returned."""
    rx = re.compile(regex)
    found = []
    for rel, path in files:
        for n, line in enumerate(read(path).splitlines(), 1):
            if rx.search(line):
                found.append("%s:%d" % (rel, n))
    return found


def files_with(files, regex):
    rx = re.compile(regex)
    return [rel for rel, path in files if rx.search(read(path))]


def git(root, *args):
    try:
        out = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def gather(root):
    raw = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.startswith(".env"):  # secrets live here on purpose; never scan or report them
                continue
            rel = os.path.relpath(os.path.join(base, f), root).replace(os.sep, "/")
            raw.append((rel, os.path.join(base, f)))
    text = [(r, p) for r, p in raw if ext(r) in TEXT_EXT and not r.endswith(".map")]
    return {
        "maps": [r for r, _ in raw if r.endswith(".map") and is_build(r)],
        "text": text,
        "build": [(r, p) for r, p in text if is_build(r) and ext(r) in SHIP_EXT],
        "client": [(r, p) for r, p in text if ext(r) in SHIP_EXT and not is_build(r) and not is_server(r)],
        "server": [(r, p) for r, p in text if ext(r) in CODE_EXT and is_server(r) and not is_build(r)],
        "code": [(r, p) for r, p in text if ext(r) in SHIP_EXT and not is_build(r)],
        "has_build": any(is_build(r) for r, _ in text),
    }


def result(num, status, evidence):
    return {"id": num, "point": POINTS[num - 1], "status": status, "evidence": evidence}


def check_all(root):
    g = gather(root)
    shipped = g["client"] + g["build"]
    out = []

    # 1 and 15 can only be judged by a person.
    out.append(result(1, "MANUAL", ["read the pricing, scoring and rules code and confirm they run in API code"]))

    # 2 plan flags read in the browser
    plan = hits(g["client"] + g["build"], PLAN_RE)
    if plan:
        out.append(result(2, "REVIEW", ["browser reads a plan flag at " + ", ".join(plan[:10])]))
    else:
        out.append(result(2, "MANUAL", ["no plan flags in client code; confirm the server decides access"]))

    # 3 prompt text in the browser
    prompts = hits(shipped, PROMPT_RE)
    out.append(result(3, "REVIEW", ["prompt-like text in client code at " + ", ".join(prompts[:10])])
               if prompts else result(3, "PASS", ["no prompt-like text in client or build files"]))

    # 4 keys in the browser
    found = []
    for name, pattern in KEY_PATTERNS:
        for loc in hits(shipped, pattern):
            found.append("%s at %s" % (name, loc))
    for loc in hits(shipped, PUBLIC_SECRET_ENV):
        found.append("public env var that looks secret at %s" % loc)
    out.append(result(4, "FAIL", found[:15]) if found else
               result(4, "PASS", ["no key-shaped strings in client or build files"]))

    # 5 source maps
    configs = [(r, p) for r, p in g["code"] if "config" in r.lower() or r.endswith("package.json")]
    cfg = hits(configs, MAP_CONFIG_RE)
    if g["maps"]:
        out.append(result(5, "FAIL", ["%d .map file(s) in build output, e.g. %s" % (len(g["maps"]), g["maps"][0])]))
    elif cfg:
        out.append(result(5, "FAIL", ["source maps turned on in config at " + ", ".join(cfg[:5])]))
    elif not g["has_build"]:
        out.append(result(5, "REVIEW", ["no build output found; build the app and re-run to check for maps"]))
    else:
        out.append(result(5, "PASS", ["no .map files in build output and no map setting in config"]))

    # 6 sign-in on API routes
    routes = [(r, p) for r, p in g["server"] if re.search(HANDLER_RE, read(p))]
    middleware = [(r, p) for r, p in g["server"] if "middleware" in r.lower()]
    if not routes:
        out.append(result(6, "MANUAL", ["no API route files found; if a hosted backend serves the data, check its access rules"]))
    else:
        bare = [r for r, p in routes if not re.search(AUTH_RE, read(p))]
        if not bare:
            out.append(result(6, "PASS", ["%d route file(s), each with a sign-in check; confirm the public ones are on purpose" % len(routes)]))
        elif any(re.search(AUTH_RE, read(p)) for _, p in middleware):
            out.append(result(6, "REVIEW", ["route files with no sign-in check of their own (middleware may cover them): " + ", ".join(bare[:10])]))
        else:
            out.append(result(6, "REVIEW", ["route files with no sign-in check: " + ", ".join(bare[:10])]))

    # 7 rate limits
    if not g["server"]:
        out.append(result(7, "MANUAL", ["no server code found; check rate limits at your host or gateway"]))
    else:
        rate = hits(g["server"], RATE_RE)
        out.append(result(7, "PASS", ["rate limiting found at " + ", ".join(rate[:5])]) if rate else
                   result(7, "FAIL", ["no rate limiting in server code"]))

    # 8 row caps
    queries = files_with(g["server"], QUERY_RE)
    caps = set(files_with(g["server"], CAP_RE))
    if not queries:
        out.append(result(8, "MANUAL", ["no database queries found in server code; check any hosted database's limits"]))
    else:
        unc = [r for r in queries if r not in caps]
        out.append(result(8, "REVIEW", ["query files with no visible row cap: " + ", ".join(unc[:10])]) if unc else
                   result(8, "PASS", ["every query file shows a limit; confirm each list query has one"]))

    # 9 unreleased features in the browser
    unrel = hits(g["client"] + g["build"], UNRELEASED_RE)
    out.append(result(9, "REVIEW", ["admin, beta or internal names in client code at " + ", ".join(unrel[:10])]) if unrel else
               result(9, "PASS", ["no admin, beta or internal names in client or build files"]))

    # 10 debug output shipped
    dbg = hits(shipped, DEBUG_RE)
    out.append(result(10, "REVIEW", ["%d console or debugger call(s) in shipped code, e.g. %s" % (len(dbg), dbg[0])]) if dbg else
               result(10, "PASS", ["no console or debugger calls in shipped code"]))

    # 11 API docs published
    docs = hits(g["client"] + g["build"] + g["server"], DOCS_RE)
    out.append(result(11, "REVIEW", ["API docs names found at " + ", ".join(docs[:10])]) if docs else
               result(11, "PASS", ["no API docs names found in the code"]))

    # 12 terms of service
    names = [r for r, _ in g["text"] if "terms" in r.split("/")[-1].lower()]
    terms = files_with(g["client"] + g["build"], TERMS_RE)  # text in shipped code, not a README
    if names or terms:
        out.append(result(12, "PASS", ["terms found: " + ", ".join((names + terms)[:5])]))
    else:
        out.append(result(12, "FAIL", ["no terms of service or terms of use found in the project"]))

    # 13 copyright notice
    copy = files_with(g["text"], COPY_RE)
    out.append(result(13, "PASS", ["copyright notice found in " + ", ".join(copy[:5]) + "; check the owner and year"]) if copy else
               result(13, "FAIL", ["no copyright notice found in the project"]))

    # 14 dated commits
    if git(root, "rev-parse", "--git-dir") is None:
        out.append(result(14, "FAIL", ["not a git repository: no dated history"]))
    else:
        count = git(root, "rev-list", "--count", "HEAD") or "0"
        first = (git(root, "log", "--reverse", "--format=%cI") or "").splitlines()
        first = first[0] if first else "none"
        remotes = git(root, "remote") or ""
        if int(count) >= 2 and remotes:
            out.append(result(14, "PASS", ["%s commits since %s; a remote is set (confirm it is private)" % (count, first)]))
        else:
            out.append(result(14, "REVIEW", ["%s commit(s), first on %s; %s" % (
                count, first, "a remote is set" if remotes else "no remote: push a private backup")]))

    # 15 trademark
    out.append(result(15, "MANUAL", ["search the app name in trademark registers, app stores, company registers, domains and handles"]))
    return out


def render(root, results):
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "REVIEW", "MANUAL")}
    lines = ["# Anti-clone scan", "", "Repo: `%s`" % os.path.basename(os.path.abspath(root)), "",
             "Automatic PASS: **%d of 15**. FAIL: %d. REVIEW: %d. MANUAL: %d." %
             (counts["PASS"], counts["FAIL"], counts["REVIEW"], counts["MANUAL"]), "",
             "| # | Point | Status | Evidence |", "|---|---|---|---|"]
    for r in results:
        ev = r["evidence"]
        shown = "; ".join(ev[:4]) + ("; (+%d more)" % (len(ev) - 4) if len(ev) > 4 else "")
        lines.append("| %d | %s | %s | %s |" % (r["id"], r["point"], r["status"], shown.replace("|", "\\|")))
    lines += ["", "PASS means nothing was found, not that the control is right. Read every REVIEW hit.", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="path to the app's repository")
    ap.add_argument("--out", help="write the markdown report here")
    ap.add_argument("--json", help="write the results as JSON here")
    args = ap.parse_args()
    root = os.path.abspath(args.repo)
    if not os.path.isdir(root):
        print("not a folder: %s" % args.repo, file=sys.stderr)
        return 2
    results = check_all(root)
    report = render(root, results)
    for path, body in ((args.out, report), (args.json, json.dumps(results, indent=2))):
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
