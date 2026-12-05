from medscribe.config import REPO_ROOT, load_config


def test_c2_prompt_targets_observed_failures_without_changing_c1_prompt():
    config = load_config()
    c1_prompt = config.prompt("c1_extract")
    c2_prompt = config.prompt("c2_extract")

    assert "Preserve evidence for negatives and history" in c2_prompt.text
    assert "duration and timing details such as" in c2_prompt.text
    assert "Keep the complete prescribed schedule together in `frequency`" in c2_prompt.text
    assert "maximum frequency and a use condition" in c2_prompt.text
    assert "Do not force a quantity into `dose`" in c2_prompt.text
    assert "cite the doctor's explicit prescription" in c2_prompt.text
    assert c1_prompt.version == "v3"
    assert c1_prompt.text == (REPO_ROOT / "prompts" / "c1_extract.v3.md").read_text()
