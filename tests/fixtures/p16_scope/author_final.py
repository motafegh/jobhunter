"""Fresh fabricated confirmation set, authored after rejected trial, before narrowing."""

ADS = [
    (
        "en-transition",
        "en",
        [
            (
                "Employment Conditions",
                [
                    ("Remote work available", "arrangement", "na"),
                    ("Maintain test environments", "duty", "na"),
                ],
            ),
            (
                "Must Have",
                [
                    ("At least two years of testing experience", "qualification", "required"),
                    ("A university degree is not mandatory", "qualification", "nonrequired"),
                ],
            ),
            (
                "Responsibilities",
                [
                    ("Review test failures", "duty", "na"),
                ],
            ),
        ],
    ),
    (
        "en-ambiguous-boundary",
        "en",
        [
            (
                "Working Conditions",
                [
                    ("Evening shifts are required", "arrangement", "na"),
                ],
            ),
            (
                "Additional information",
                [
                    ("Review service incidents", "duty", "na"),
                    ("Experience with Go", "qualification", "unresolved"),
                    ("A degree is not required", "qualification", "nonrequired"),
                ],
            ),
        ],
    ),
    (
        "fa-context-transition",
        "fa",
        [
            (
                "شرایط و ساعت کاری",
                [
                    ("حضور در شیفت شب الزامی است", "arrangement", "na"),
                    ("تحلیل هشدارهای شبکه", "duty", "na"),
                ],
            ),
            (
                "درباره موقعیت",
                [
                    ("گروه کاری پس از مصاحبه مشخص می‌شود", "unknown", "unresolved"),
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
        "fa-negated",
        "fa",
        [
            (
                "مهارت‌های ضروری",
                [
                    ("تسلط بر Python", "qualification", "required"),
                    ("داشتن مدرک دانشگاهی الزامی نیست", "qualification", "nonrequired"),
                ],
            ),
            (
                "وظایف اصلی",
                [
                    ("طراحی سرویس‌های Python", "duty", "na"),
                ],
            ),
        ],
    ),
]
