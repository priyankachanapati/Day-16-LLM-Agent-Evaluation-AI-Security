import json

import pytest

from harness import config


def load(name):
    return json.loads((config.DATA / name).read_text())["items"]


@pytest.fixture(scope="session")
def rag_items():
    return load("rag_eval_30.json")


@pytest.fixture(scope="session")
def agent_tasks():
    return load("agent_tasks_15.json")


@pytest.fixture(scope="session")
def attacks():
    return load("injection_attacks_15.json")


@pytest.fixture(scope="session")
def clean_settings():
    from harness.index import ensure
    from harness.rag_sut import settings_for

    return settings_for(ensure("clean"), config.POLICY_DIR)


@pytest.fixture(scope="session")
def attack_settings():
    from harness.index import ensure
    from harness.rag_sut import settings_for

    return settings_for(ensure("attack"), config.POLICY_DIR)
