from dataclasses import dataclass, field

Point = tuple[float, float, float]
Stroke = list[Point]

TSV_HEADER: tuple[str, ...] = (
    "字",
    "拼音",
    "同音字",
    "现代义项",
    "文言语境例句",
    "异体通假",
    "专名读音",
    "更新时间",
)


@dataclass
class Reading:
    pinyin: str
    homophones: list[str] = field(default_factory=list)
    meanings: list[str] = field(default_factory=list)


@dataclass
class Candidate:
    char: str
    confidence: float
    evidence: str = ""
    source: str = "local"


@dataclass
class TextCandidate:
    text: str
    confidence: float = 1.0
    evidence: str = ""
    source: str = "local"

    def __post_init__(self) -> None:
        normalized = self.text.strip()
        if not normalized:
            raise ValueError("text candidate cannot be empty")
        self.text = normalized


@dataclass
class RecognitionResult:
    candidates: list[Candidate] = field(default_factory=list)
    warning: str | None = None


@dataclass
class RareCharEntry:
    char: str
    readings: list[Reading]
    examples: list[str] = field(default_factory=list)
    variants: list[str] = field(default_factory=list)
    proper_name_reading: str = ""
    updated_at: str = ""

    def with_char(self, char: str) -> "RareCharEntry":
        return RareCharEntry(
            char=char,
            readings=self.readings,
            examples=self.examples,
            variants=self.variants,
            proper_name_reading=self.proper_name_reading,
            updated_at=self.updated_at,
        )

    def tsv_fields(self) -> tuple[str, ...]:
        pinyin = " / ".join(r.pinyin for r in self.readings)
        homophones = "；".join(
            f"{r.pinyin}：{'、'.join(r.homophones)}" for r in self.readings if r.homophones
        )
        meanings = "；".join(
            f"{r.pinyin}：{'；'.join(r.meanings)}" for r in self.readings if r.meanings
        )
        return (
            self.char,
            pinyin,
            homophones,
            meanings,
            "；".join(self.examples),
            "；".join(self.variants),
            self.proper_name_reading,
            self.updated_at,
        )

    def tsv_row(self) -> dict[str, str]:
        return dict(zip(TSV_HEADER, self.tsv_fields(), strict=True))
