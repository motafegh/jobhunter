"""Source-first fabricated transition holdout; no candidate imports."""

ADS = [
    (
        "en-scope-lab",
        "en",
        [
            (
                "Working Conditions",
                [
                    ("Maintain laboratory systems", "duty", "na"),
                    ("At least four years of research experience", "qualification", "required"),
                    ("A doctorate is not required", "qualification", "nonrequired"),
                ],
            ),
            (
                "Required Qualifications",
                [
                    ("At least four years of research experience", "qualification", "required"),
                    ("A doctorate is not required", "qualification", "nonrequired"),
                ],
            ),
            (
                "Further details",
                [
                    ("At least four years of research experience", "qualification", "unresolved"),
                    ("A doctorate is not required", "qualification", "nonrequired"),
                    ("Team placement will be discussed", "unknown", "unresolved"),
                ],
            ),
        ],
    ),
    (
        "en-scope-ops",
        "en",
        [
            (
                "Employment Conditions",
                [
                    ("Evening shifts are required", "arrangement", "na"),
                ],
            ),
            (
                "Must Have",
                [
                    ("At least five years of network experience", "qualification", "required"),
                    ("A certificate is not required", "qualification", "nonrequired"),
                ],
            ),
            (
                "Responsibilities",
                [
                    ("Review network incidents", "duty", "na"),
                ],
            ),
        ],
    ),
    (
        "fa-scope",
        "fa",
        [
            (
                "شرایط همکاری",
                [
                    ("کار به صورت حضوری", "arrangement", "na"),
                ],
            ),
            (
                "درباره موقعیت",
                [
                    ("حوزه تخصصی بعداً مشخص می‌شود", "unknown", "unresolved"),
                    ("میزان سفر پس از گفتگو مشخص می‌شود", "unknown", "unresolved"),
                ],
            ),
            (
                "وظایف اصلی",
                [
                    ("بررسی گزارش‌های API", "duty", "na"),
                ],
            ),
        ],
    ),
    (
        "fa-graph",
        "fa",
        [
            (
                "شرایط احراز:",
                [
                    ("داشتن گواهینامه یا دانش معادل الزامی است", "qualification", "required"),
                ],
            ),
            (
                "وظایف اصلی",
                [
                    ("تحلیل هشدارهای EDR", "duty", "na"),
                ],
            ),
            (
                "شرایط و ساعت کاری",
                [
                    ("حضور در شیفت شب الزامی است", "arrangement", "na"),
                ],
            ),
            (
                "درباره موقعیت",
                [
                    ("تیم نهایی بعداً مشخص می‌شود", "unknown", "unresolved"),
                ],
            ),
        ],
    ),
]
# Meaning in ambiguous headings: a bare lower bound can describe a desired
# profile but does not independently establish mandatory employer scope.
