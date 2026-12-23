import tomllib

from invoicematch.rules_file import load_rules
from invoicematch.wording.templates import explain

from evaluation.paths import RULES, SEEDS
from evaluation.run import pair_seeds
from evaluation.writing import cases_in, load_words, summarise_texts, write_all


class Echo:
    model = "echo"

    def ask(self, instructions: str, data: str, schema: dict) -> object:
        return {"text": "Everything matches, please approve this invoice."}


def test_every_development_case_has_a_standard_text_and_bad_llm_text_is_counted(tmp_path):
    split, wording = tomllib.loads(SEEDS.read_text())["development"], load_words()
    cases = cases_in(pair_seeds(split), tmp_path, load_rules(RULES))
    texts = [explain(mismatch, wording) for case in cases for mismatch in case.mismatches]
    assert len(cases) >= 20
    assert not [text for text in texts if "{" in text or "check by a person" in text]
    totals = summarise_texts(write_all(cases, wording, Echo()))
    assert totals["explanation"]["different_cases"] == len(cases)
    assert [found["accepted"] for found in totals.values()] == [0, 0]
