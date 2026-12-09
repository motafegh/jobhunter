"""Section and eligibility evidence for the opt-in original-source brief."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import replace

from jobhunter.source_item_candidate_b2 import _REQUIRED, B2SourceCandidate, SourceItemCandidate
from jobhunter.source_item_candidate_b2_v4_dom import DomOriginalGroup
from jobhunter.source_item_candidate_b2_v5_dom import _BEHAVIOR, _NON_REQUIRED, _PREFERRED
from jobhunter.source_item_candidate_b2_v7_dom import _full_heading
from jobhunter.source_span_identity import OriginalSourceAnchor, bind_original_source_span
from jobhunter.translation_store import TranslationSourceVersion

_REQUIRED_HEADING = re.compile(
    r"(?:شرایط احراز|مهارت(?:[‌ ]*های|[‌ ]*ها و (?:توانمندی|تجربه)[‌ ]*های) مورد[‌ ]*نیاز|"
    r"مهارت[‌ ]*ها و تجربیات مورد[‌ ]*نیاز|مهارت[‌ ]*ها و الزامات فنی)",
)
_PREFERRED_HEADING = re.compile(
    r"(?:مهارت[‌ ]*های مزیتی|(?:مهارت[‌ ]*هایی که )?مزیت محسوب می[‌ ]*شو(?:د|ند)|"
    r"موارد زیر امتیاز مثبت محسوب می[‌ ]*شوند)",
)
_DUTIES_HEADING = re.compile(r"شرح مسئولیت[‌ ]*ها")
_GENERAL_SKILLS_HEADING = re.compile(r"مهارت[‌ ]*های (?:فنی(?: و تخصصی)?|تخصصی)")
_EXPECTATIONS_HEADING = re.compile(
    r"ویژگی[‌ ]*های (?:(?:فردی )?مورد انتظار|فردی و مدیریتی)"
)
_EXPERIENCE_OPEN = re.compile(r"^(?:experience with|experience in|تجربه|سابقه)(?!\w)", re.I)
_EDUCATION_HEADING = re.compile(r"(?:تحصیلات|education)", re.I)
_BENEFITS_HEADING = re.compile(r"مزایای همکاری با .{1,60}")
_COMPANY_HEADING = re.compile(r"معرفی (?:شرکت|سازمان)")
_CONDITIONS_HEADING = re.compile(r"(?:شرایط کاری|شرایط همکاری(?: و محل فعالیت)?)")
_BULLET = re.compile(r"^\s*[•●▪◦*–-]\s+")
_WORK_FIELD = re.compile(
    r"(?:location|work location|working (?:hours|days)|work schedule|"
    r"محل (?:کار|فعالیت|شرکت)|موقعیت مکانی(?: شرکت)?|ساعات? کاری)\s*[:：]\s*\S",
    re.I,
)
_INVITATION = re.compile(
    r"(?:if you (?:enjoy|are interested in) [^.!?;]+,\s*we(?: would|['’]d) love to hear from you"
    r"|اگر (?:از|به) [^.!؟؛]+ (?:لذت می[‌ ]*برید|علاقه[‌ ]*مند)[^.!؟؛]*"
    r"،\s*خوشحال می[‌ ]*شویم با شما همکاری کنیم)[.!؟]?",
    re.I,
)
_UNRESTRICTED = re.compile(
    r"(?:مهم نیست|اهمیت ندارد|فرقی ندارد|بدون محدودیت|"
    r"does not matter|not required|any|no (?:restriction|requirement))",
    re.I,
)
_UNSPECIFIED = re.compile(r"(?:—|-|نامشخص|ذکر نشده|unspecified|not specified)", re.I)
_EDUCATION_WAIVER = re.compile(
    r"^(?:تحصیلات|مدرک تحصیلی) (?:مهم نیست|اهمیت ندارد|الزامی نیست|ضروری نیست)"
    r"(?=$|[،,.؛;!])|"
    r"^(?:(?:a |an )?(?:(?:college|university) )?degree|formal education) "
    r"(?:is not required|is not necessary|does not matter)(?=$|[,.;!])|"
    r"^no (?:(?:college|university) )?degree (?:is )?required(?=$|[,.;!])",
    re.I,
)
_CONNECTOR = re.compile(r"(?<!\w)(?:and/or|or|و[ /]?یا|یا)(?!\w)", re.I)
_EXAMPLE = re.compile(r"(?<!\w)(?:مانند|نظیر|برای مثال|such as|for example|e\.g\.)(?!\w)", re.I)
_CONDITION = re.compile(r"\b(?:unless|except|only|however|مگر|اما|فقط|به جز|به شرط)\b", re.I)
_ADVANTAGE = re.compile(r"(?:امتیاز|مزیت) (?:مثبت )?محسوب می[‌ ]*شو(?:د|ند)")
_NOT_ADVANTAGE = re.compile(r"\b(?:not preferred|not an? advantage|مزیت نیست)\b", re.I)
_QUALIFICATION_SECTIONS = {"required_qualification", "preferred_qualification"}


def _section_role(group: DomOriginalGroup, following: DomOriginalGroup | None) -> str | None:
    if group.in_list or _is_work_field(group.exact_text):
        return None
    title = group.exact_text.strip().lstrip("|").strip().rstrip(":：").strip()
    title = title.replace("ي", "ی").replace("ك", "ک")
    next_is_item = following is not None and (
        following.in_list or bool(_BULLET.match(following.exact_text))
    )
    is_standalone = (
        group.in_html_heading or group.in_emphasis or next_is_item
        or group.exact_text.endswith((":", "："))
    )
    if not is_standalone:
        return None
    for role, pattern in (
        ("required_qualification", _REQUIRED_HEADING),
        ("preferred_qualification", _PREFERRED_HEADING),
        ("candidate_qualification", _GENERAL_SKILLS_HEADING),
        ("behavioral_expectation", _EXPECTATIONS_HEADING),
        ("work_duty", _DUTIES_HEADING),
        ("education", _EDUCATION_HEADING),
        ("benefit", _BENEFITS_HEADING),
        ("context", _COMPANY_HEADING),
        ("work_arrangement", _CONDITIONS_HEADING),
    ):
        if pattern.fullmatch(title):
            return role
    known = _full_heading(replace(group, exact_text=title), next_in_list=next_is_item)
    if known is not None:
        return known
    # Employers also use heading elements to emphasize entire statements.
    # Unknown short labels bound a section, while sentence-like content survives.
    if len(title) <= 115 and not title.startswith(("«", "“", '"')) and (
        group.in_html_heading or (group.in_emphasis and group.exact_text.endswith((":", "：")))
    ) and not title.endswith((".", "!", "؛")):
        return "unresolved"
    return None


def _in_section(
    item: SourceItemCandidate, role: str, *, full_group: DomOriginalGroup | None
) -> SourceItemCandidate:
    text = _BULLET.sub("", item.anchor.exact_text).strip()
    if education_waiver(item):
        return replace(
            item, category="candidate_qualification", employer_strength="unresolved",
            qualifier="negative_explicit", evidence_basis="explicit_original_wording",
        )
    if (
        full_group is not None
        and role not in {*_QUALIFICATION_SECTIONS, "work_duty"}
        and _is_work_field(text)
    ):
        return replace(
            item, category="work_arrangement", employer_strength="not_applicable",
            qualifier="not_applicable", evidence_basis="explicit_original_wording",
        )
    if item.evidence_basis == "original_section_context" and (
        (role == "context" and item.category in {"benefit", "work_arrangement"})
        or (
            item.category == "work_arrangement" and full_group is not None
            and not full_group.in_list and _INVITATION.fullmatch(text)
        )
    ):
        return replace(
            item, category="context", employer_strength="not_applicable",
            qualifier="not_applicable",
            evidence_basis=(
                "original_section_context" if role == "context" else "explicit_original_wording"
            ),
        )
    if role == "benefit" and item.category == "candidate_qualification":
        return replace(
            item, category="unresolved", employer_strength="unresolved",
            qualifier="unresolved", evidence_basis="original_section_context",
        )
    optional = bool(_NON_REQUIRED.search(text))
    additional_advantage = bool(_ADVANTAGE.search(text))
    negated_advantage = bool(_NOT_ADVANTAGE.search(text))
    explicitly_preferred = (
        (additional_advantage or bool(_PREFERRED.search(text))) and not negated_advantage
    )
    if (
        role == "behavioral_expectation"
        and item.category in {"behavioral_expectation", "unresolved"}
        and _EXPERIENCE_OPEN.match(text)
    ):
        return replace(
            item, category="candidate_qualification", employer_strength="unresolved",
            qualifier="unresolved", evidence_basis="explicit_original_wording",
        )
    if (
        item.category == "candidate_qualification" and additional_advantage
        and explicitly_preferred and not optional
    ):
        return replace(
            item, employer_strength="preferred", qualifier="positive_explicit",
            evidence_basis="explicit_original_wording",
        )
    if role == "candidate_qualification" and item.category == "candidate_qualification":
        if optional:
            return replace(
                item, employer_strength="unresolved", qualifier="negative_explicit",
                evidence_basis="explicit_original_wording",
            )
        if item.evidence_basis == "original_section_context":
            # A general skills heading identifies the topic. The item wording
            # or a more specific section must support a strength label.
            if explicitly_preferred:
                return replace(
                    item, employer_strength="preferred", qualifier="positive_explicit",
                    evidence_basis="explicit_original_wording",
                )
            return replace(item, employer_strength="unresolved", qualifier="unresolved")
    inherited_benefit = (
        item.category == "benefit" and item.evidence_basis == "original_section_context"
    )
    if role not in _QUALIFICATION_SECTIONS or _BEHAVIOR.match(text):
        return item
    if not inherited_benefit and item.category not in {
        "candidate_qualification", "context", "unresolved", "work_duty",
    }:
        return item
    if optional:
        strength, qualifier, basis = "unresolved", "negative_explicit", "explicit_original_wording"
    elif negated_advantage or (role == "preferred_qualification" and _REQUIRED.search(text)):
        strength, qualifier, basis = "unresolved", "unresolved", "explicit_original_wording"
    elif explicitly_preferred:
        strength, qualifier, basis = "preferred", "positive_explicit", "explicit_original_wording"
    else:
        strength = "required" if role == "required_qualification" else "preferred"
        qualifier, basis = "positive_explicit", "original_section_context"
    return replace(
        item, category="candidate_qualification", employer_strength=strength,
        qualifier=qualifier, evidence_basis=basis,
    )


def brief_items(
    source: TranslationSourceVersion,
    candidate: B2SourceCandidate,
    dom: tuple[DomOriginalGroup, ...],
) -> list[tuple[SourceItemCandidate, OriginalSourceAnchor | None]]:
    """Use preceding, independently bounded source headings and exact item spans."""
    sections = []
    previous_role = None
    for i, group in enumerate(dom):
        following = dom[i + 1] if i + 1 < len(dom) else None
        role = _section_role(group, following)
        if role is not None:
            heading = bind_original_source_span(
                source, char_start=group.char_start, char_end=group.char_end
            )
            holds_previous_strength = (
                role in {"unresolved", "behavioral_expectation"}
                and previous_role in _QUALIFICATION_SECTIONS
            )
            sections.append((heading, role, holds_previous_strength))
            previous_role = role
    starts = [heading.char_start for heading, _, _ in sections]
    # Older classifiers can mistake a short waiver or a labeled value for a
    # header. Recover the exact block when no existing item covers it.
    source_items = list(candidate.items)
    for group in dom:
        if not (_is_education_waiver(group.exact_text) or _is_work_field(group.exact_text)):
            continue
        if any(
            item.anchor.char_start < group.char_end and group.char_start < item.anchor.char_end
            for item in source_items
        ):
            continue
        source_items.append(SourceItemCandidate(
            anchor=bind_original_source_span(
                source, char_start=group.char_start, char_end=group.char_end
            ),
            category="unresolved", employer_strength="unresolved",
            evidence_basis="explicit_original_wording", heading=None, qualifier="unresolved",
        ))
    full_groups = {(group.char_start, group.char_end): group for group in dom}
    items = []
    for item in sorted(source_items, key=lambda item: item.anchor.char_start):
        start, end = item.anchor.char_start, item.anchor.char_end
        index = bisect_right(starts, start)
        heading, role, holds_strength = (
            sections[index - 1] if index else (None, "unresolved", False)
        )
        if heading and end <= heading.char_end:
            continue  # A section title is never itself a job claim.
        crosses_heading = bool(
            (heading and start < heading.char_end) or (index < len(starts) and starts[index] < end)
        )
        if crosses_heading:
            heading, role = None, "unresolved"
        if crosses_heading or (
            holds_strength and item.employer_strength in {"required", "preferred"}
            and item.evidence_basis == "original_section_context"
        ):
            item = replace(
                item, category="unresolved", employer_strength="unresolved",
                qualifier="unresolved", evidence_basis="explicit_original_wording",
            )
        items.append((_in_section(item, role, full_group=full_groups.get((start, end))), heading))
    return items


def board_value_state(value: str) -> str:
    text = value.strip().replace("ي", "ی").replace("ك", "ک")
    if not text or _UNSPECIFIED.fullmatch(text):
        return "unspecified"
    if _UNRESTRICTED.fullmatch(text):
        return "explicitly_unrestricted"
    return "listed_value"


def _is_education_waiver(text: str) -> bool:
    text = _BULLET.sub("", text).strip().replace("ي", "ی").replace("ك", "ک")
    match = _EDUCATION_WAIVER.match(text)
    return bool(match and not _CONDITION.search(text, match.end()))


def _is_work_field(text: str) -> bool:
    text = _BULLET.sub("", text).strip().replace("ي", "ی").replace("ك", "ک")
    return bool(_WORK_FIELD.match(text))


def education_waiver(item: SourceItemCandidate) -> bool:
    return _is_education_waiver(item.anchor.exact_text)


def alternative_wording(item: SourceItemCandidate) -> str | None:
    text = item.anchor.exact_text
    connector = _CONNECTOR.search(text)
    if connector is None:
        return None
    if _EXAMPLE.search(text, 0, connector.start()):
        return "illustrative_examples"
    return "alternatives_in_original_wording"
