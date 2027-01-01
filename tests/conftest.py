import importlib.util
import json
from pathlib import Path

import pytest

from engine.models import Puzzle

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def official_check():
    """The supplied checker, loaded unchanged."""
    spec = importlib.util.spec_from_file_location("check_puzzle", ROOT / "check_puzzle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check


@pytest.fixture
def sample_dict() -> dict:
    return json.loads((ROOT / "sample_puzzle.json").read_text(encoding="utf-8"))


@pytest.fixture
def sample(sample_dict) -> Puzzle:
    return Puzzle.model_validate(sample_dict)
