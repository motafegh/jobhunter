"""Source-first fabricated holdout, authored before development candidate tuning.

Each section has an explicit markup heading and individually authored assertions.
The expected labels are not input to any candidate. No actual employer records.
"""

ADS = [
    (
        "fa-systems",
        "fa",
        [
            (
                "مسئولیت‌های اصلی",
                [
                    (
                        "پایش سرویس‌ها و رفع خطاهای شیفت شب",
                        "duty",
                        "na",
                        "stated",
                        "Monitoring and repairing are actions even at night.",
                    ),
                ],
            ),
            (
                "شرایط همکاری",
                [
                    (
                        "حضور در شیفت شب الزامی است",
                        "arrangement",
                        "na",
                        "stated",
                        "Attendance schedule, not repairing systems.",
                    ),
                    (
                        "پشتیبانی از سامانه در زمان قطعی",
                        "duty",
                        "na",
                        "stated",
                        "Assigned support action even under conditions.",
                    ),
                ],
            ),
            (
                "شرایط احراز:",
                [
                    (
                        "حداقل سه سال سابقه در مدیریت شبکه",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Explicit minimum prior experience.",
                    ),
                    (
                        "حداقل دو سال سابقه الزامی نیست",
                        "qualification",
                        "nonrequired",
                        "explicit_not_required",
                        "Minimum explicitly negated.",
                    ),
                ],
            ),
        ],
    ),
    (
        "fa-data",
        "fa",
        [
            (
                "مهارت‌های ضروری",
                [
                    (
                        "آشنایی با SQL",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Required heading governs familiarity.",
                    ),
                    (
                        "تسلط بر Python مزیت محسوب می‌شود",
                        "qualification",
                        "preferred",
                        "explicit_preferred",
                        "Explicit preference.",
                    ),
                ],
            ),
            (
                "شرایط و ساعت کاری",
                [
                    ("کار به صورت حضوری", "arrangement", "na", "stated", "Work arrangement."),
                    (
                        "تحلیل گزارش‌های فروش در پایان روز",
                        "duty",
                        "na",
                        "stated",
                        "Analysis is an actual assigned task.",
                    ),
                ],
            ),
            (
                "درباره موقعیت",
                [
                    (
                        "نوع ابزار یا حوزه تخصصی پس از گفتگو مشخص می‌شود",
                        "unknown",
                        "unresolved",
                        "ambiguous_or",
                        "Unspecified choice, not eligibility.",
                    ),
                ],
            ),
        ],
    ),
    (
        "en-ops",
        "en",
        [
            (
                "Responsibilities",
                [
                    (
                        "Monitor databases during night shifts",
                        "duty",
                        "na",
                        "stated",
                        "Monitoring is work, not availability.",
                    ),
                ],
            ),
            (
                "Working Conditions",
                [
                    (
                        "Night shifts are required",
                        "arrangement",
                        "na",
                        "stated",
                        "Scheduling requirement.",
                    ),
                    (
                        "Respond to production incidents",
                        "duty",
                        "na",
                        "stated",
                        "Real assigned action despite heading.",
                    ),
                ],
            ),
            (
                "Must Have",
                [
                    (
                        "At least three years of database experience",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Explicit prior experience.",
                    ),
                    (
                        "A degree is not required",
                        "qualification",
                        "nonrequired",
                        "explicit_not_required",
                        "Explicit negation.",
                    ),
                ],
            ),
        ],
    ),
    (
        "en-research",
        "en",
        [
            (
                "Technical Skills",
                [
                    (
                        "Experience with Julia or similar tools",
                        "qualification",
                        "unresolved",
                        "required_section_similar_options",
                        "Unspecified strength, illustrative options.",
                    ),
                    (
                        "Familiarity with statistics is preferred",
                        "qualification",
                        "preferred",
                        "explicit_preferred",
                        "Explicit preference.",
                    ),
                ],
            ),
            (
                "Responsibilities",
                [
                    (
                        "Design experiments and assess results",
                        "duty",
                        "na",
                        "stated",
                        "Actual work.",
                    ),
                ],
            ),
            (
                "Employment Conditions",
                [
                    ("Remote work available", "arrangement", "na", "stated", "Work location."),
                ],
            ),
            (
                "About the role",
                [
                    (
                        "Team assignment will be discussed later",
                        "unknown",
                        "unresolved",
                        "stated",
                        "No specific duty or eligibility established.",
                    ),
                ],
            ),
        ],
    ),
]
