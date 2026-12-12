"""`--max-path-length` stops the deep path where it would pass the cap, and builds it as deep as fits.

It counts bytes below --dir, the leaf file included, so a caller whose client limits the whole path only has
to subtract what sits above --dir.
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from conftest import HAMMER, fshammer

# what the variant's own fresh() names look like, with a seq far past anything a run reaches
ROOT_BELOW = os.path.join("w12-namespace", "longpath-123456")


@pytest.fixture(autouse=True)
def no_cap_after():
    """The cap is a module global, so put it back for whatever runs next in this process."""
    yield
    fshammer.MAX_PATH_LENGTH = None


def plan_at(cap: int | None, directory: str = "/mnt/fsh") -> tuple[str, list[str]]:
    """The plan under a variant-shaped root, at this cap."""
    fshammer.MAX_PATH_LENGTH = cap
    root = os.path.join(directory, ROOT_BELOW)
    return root, fshammer.deep_path_plan(root, directory)


def old_loop(root: str) -> list[str]:
    """The loop the variant ran before the cap existed, minus the mkdir."""
    made, here, depth = [], root, 0
    while len(here) < 3000 and depth < 120:
        here = os.path.join(here, "component-of-a-fairly-long-name-%03d" % depth)
        made.append(here)
        depth += 1
    return made


def test_the_default_is_the_path_it_always_built() -> None:
    """With no cap the plan is the old loop's, for a short --dir and for one deep enough to stop it early."""
    for directory in ("/mnt/fsh", "/" + "d" * 2500):
        root, plan = plan_at(None, directory)
        assert plan == old_loop(root), f"under {directory[:20]}… the default plan is no longer the old loop"
    _, plan = plan_at(None)
    print(f"  no cap: {len(plan)} levels, {len(plan[-1])} characters, as before")


def test_a_capped_path_fits_and_is_as_deep_as_fits() -> None:
    """Every leaf fits the cap, and one level more would not."""
    for cap in (fshammer.MIN_PATH_LENGTH, 1000, 2032):
        _, plan = plan_at(cap)
        leaf = os.path.join(plan[-1], fshammer.DEEP_PATH_LEAF)
        below = fshammer.path_below(leaf, "/mnt/fsh")
        assert below <= cap, f"a cap of {cap} built a leaf {below} bytes below --dir"
        deeper = os.path.join(plan[-1], fshammer.DEEP_PATH_COMPONENT % len(plan), fshammer.DEEP_PATH_LEAF)
        assert fshammer.path_below(deeper, "/mnt/fsh") > cap, f"a cap of {cap} stopped at {len(plan)} levels with room for another"
        assert len(plan) >= 4, f"a cap of {cap} built only {len(plan)} levels, which is not a deep path"
        print(f"  cap {cap}: {len(plan)} levels, leaf {below} bytes below --dir")


def test_the_cap_counts_bytes_below_dir_and_nothing_above() -> None:
    """What sits above --dir is never counted; what sits below it is counted in bytes, not characters."""
    _, short = plan_at(1000, "/mnt/fsh")
    _, long = plan_at(1000, "/" + "d" * 900)
    assert len(short) == len(long), "the length of --dir itself changed how deep a capped path goes"

    assert fshammer.path_below("/mnt/fsh/é/leaf.bin", "/mnt/fsh") == len("é/leaf.bin") + 1, \
        "a two-byte character must count as two"


def test_an_out_of_band_cap_is_refused() -> None:
    """A cap too small for a deep path is rejected at argument parsing."""
    def argv_error(cap: str, extra: list[str]) -> str:
        """The argparse error for this invocation; a second bad switch fails parsing before anything is written."""
        proc = subprocess.run(
            [sys.executable, str(HAMMER), "--dir", "/tmp", "--max-path-length", cap, *extra],
            capture_output=True, text=True, check=False)
        assert proc.returncode != 0, f"--max-path-length {cap} {' '.join(extra)} was accepted"
        return proc.stderr

    for cap in (str(fshammer.MIN_PATH_LENGTH - 1), "0", "-1"):
        message = argv_error(cap, [])
        assert f"--max-path-length {cap}: must be at least" in message, \
            f"--max-path-length {cap} failed for some other reason: {message.strip()[-300:]}"
    # control: a legal cap passes that check, so the run dies on the second bad switch instead
    message = argv_error(str(fshammer.MIN_PATH_LENGTH), ["--declare-gap", "nosuchphase"])
    assert "no phase called" in message, \
        f"the control did not reach the declare-gap validation, so it proves nothing: {message.strip()[-300:]}"
    assert "must be at least" not in message, \
        f"a legal cap was rejected, so the guard above proves nothing: {message.strip()[-300:]}"
