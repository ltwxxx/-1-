from backend.app.input_parser import InputParser
from backend.app.schemas import NormalizedRequirement, ParsedRequirement, RawInput


class FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeLLM:
    def __init__(self, content: str) -> None:
        self.content = content

    def invoke(self, messages):
        return FakeMessage(self.content)


def test_input_parser_success():
    parser = InputParser(
        llm=FakeLLM(
            '{"ok":true,"parsed":{"material_name":"普通水性环氧自流平","category_hint":"地面","specs":["2mm"],"unit":"m2","quantity":1,"brand_constraints":[],"country_constraints":["国内"],"keywords":["普通水性环氧自流平","2mm"]},"confidence":0.95}'
        )
    )
    result = parser.parse(RawInput(name="普通水性环氧自流平 2mm", feature="规格尺寸：2mm", unit="m2", quantity=1))
    assert result.ok is True
    assert result.parsed.material_name == "普通水性环氧自流平"


def test_input_parser_invalid_json_falls_back_to_best_effort():
    parser = InputParser(llm=FakeLLM("不是 JSON"))
    result = parser.parse(RawInput(name="地面想做耐磨一点的环氧效果", feature="地下车库地面，想找接近的地坪做法"))
    assert result.ok is True
    assert result.confidence < 0.6
    assert "best_effort_parse_used" in result.debug
    assert result.parsed.keywords


def test_input_parser_low_confidence_continues_search():
    parser = InputParser(
        llm=FakeLLM(
            '{"ok":true,"parsed":{"material_name":"普通水性环氧自流平","specs":[],"keywords":[]},"confidence":0.2}'
        )
    )
    result = parser.parse(RawInput(name="普通水性环氧自流平", feature="未知"))
    assert result.ok is True
    assert result.confidence == 0.2
    assert "AI input parse low confidence, continue best-effort search" in result.debug


def build_requirement() -> NormalizedRequirement:
    raw = RawInput(name="普通水性环氧自流平 2mm", feature="规格尺寸：2mm", unit="m2", quantity=1, country="国内")
    parsed = ParsedRequirement(
        material_name="普通水性环氧自流平",
        category_hint="地面",
        specs=["2mm"],
        unit="m2",
        quantity=1,
        country_constraints=["国内"],
        keywords=["普通水性环氧自流平", "2mm"],
    )
    return NormalizedRequirement(raw=raw, parsed=parsed, confidence=0.95)