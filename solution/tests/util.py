"""Test helpers: temp git repos and fake secrets.

Fake secrets are assembled at runtime from pieces, so no committed file ever
contains a secret-shaped string (./check greps every file in the repo).
"""

import os
import random
import shutil
import string
import subprocess
import tempfile
from pathlib import Path

# The session that builds this plugin sets this; the tests mustn't inherit it.
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)

_GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid",
                GIT_CONFIG_NOSYSTEM="1", HOME=tempfile.gettempdir())


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo)] + list(args), env=_GIT_ENV, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()


def make_repo(branch="main"):
    d = Path(tempfile.mkdtemp(prefix="twice-test-")).resolve()
    subprocess.run(["git", "init", "-q", str(d)], check=True, env=_GIT_ENV)
    git(d, "checkout", "-q", "-b", branch)
    git(d, "commit", "-q", "--allow-empty", "-m", "init")
    return d


def make_dir():
    return Path(tempfile.mkdtemp(prefix="twice-nogit-")).resolve()


def rm(path):
    shutil.rmtree(str(path), ignore_errors=True)


def _rand(n, alphabet=string.ascii_letters + string.digits, seed=7):
    rng = random.Random(seed + n)
    return "".join(rng.choice(alphabet) for _ in range(n))


class Fake:
    """Each attribute is a realistic-shaped fake secret, built at runtime."""
    anthropic = "sk-" + "ant-" + "api03-" + _rand(40)
    openai = "sk-" + "proj-" + _rand(40)
    github = "gh" + "p_" + _rand(36)
    github_pat = "github" + "_pat_" + _rand(40)
    npm = "np" + "m_" + _rand(36)
    aws = "AK" + "IA" + _rand(16, string.ascii_uppercase + string.digits)
    slack = "xo" + "xb-" + _rand(12, string.digits) + "-" + _rand(24)
    stripe = "sk" + "_live_" + _rand(24)
    google = "AI" + "za" + _rand(35)
    jwt = "ey" + "J" + _rand(20) + "." + "ey" + "J" + _rand(30) + "." + _rand(43)
    bearer = _rand(40)
    password = "hunter2-staging-991"
    url_password = "pg" + _rand(14)
    random_token = _rand(40, seed=99)
    pem_body = _rand(64, string.ascii_letters + string.digits + "+/")

    @classmethod
    def pem(cls):
        return ("-----BEGIN " + "RSA PRIVATE" + " KEY-----\n" + cls.pem_body + "\n"
                + "-----END " + "RSA PRIVATE" + " KEY-----")

    @classmethod
    def url(cls):
        return "postgres" + "://app:" + cls.url_password + "@db.internal:5432/app"
