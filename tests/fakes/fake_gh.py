"""A fake `gh` for the tests. It never contacts GitHub.

    gh api user --jq .login   prints $FAKE_GH_LOGIN when GH_TOKEN equals $FAKE_GH_GOOD_TOKEN,
                              else fails like a refused token (and echoes the token on stderr,
                              so the redaction is tested on the failure path too).
    gh echo-token             prints the token it received, to test redaction.
    gh env-check              prints which token-ish variables it can see (names only).
"""

import os
import sys


def main():
    args = sys.argv[1:]
    tok = os.environ.get("GH_TOKEN", "")
    if args[:2] == ["api", "user"]:
        if tok and tok == os.environ.get("FAKE_GH_GOOD_TOKEN"):
            print(os.environ.get("FAKE_GH_LOGIN", "someone"))
            return 0
        sys.stderr.write("HTTP 401: Bad credentials (token {})\n".format(tok))
        return 1
    if args[:1] == ["echo-token"]:
        print("the token is " + tok)
        return 0
    if args[:1] == ["env-check"]:
        names = [n for n in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GH_HOST") if n in os.environ]
        print(",".join(names))
        return 0
    sys.stderr.write("fake gh: unsupported\n")
    return 64


if __name__ == "__main__":
    sys.exit(main())
