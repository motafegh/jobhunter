"""Fabricated source-first expectations, authored before parser execution.

No parser imports or derived semantic labels. English and Persian cases are
parallel topical challenges, not asserted translations of one another.
"""

ADS = [
    (
        "en-platform",
        "en",
        [
            (
                "Must Have",
                [
                    (
                        "Proficiency in Python",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Mandatory section names proficiency, not paid years.",
                        None,
                    ),
                    (
                        "Experience with Docker is preferred",
                        "qualification",
                        "preferred",
                        "explicit_preferred",
                        "Explicit preference overrides heading.",
                        None,
                    ),
                    (
                        "A degree is not required",
                        "qualification",
                        "nonrequired",
                        "explicit_not_required",
                        "Negation rules out a mandatory degree, not necessarily preference.",
                        None,
                    ),
                    (
                        "Ability to communicate clearly",
                        "behavior",
                        "contextual_behavior",
                        "behavior_in_mandatory_section",
                        "Communication is behavioral; Must Have may make it mandatory,"
                        " not a technical or paid-experience qualification.",
                        None,
                    ),
                ],
            ),
            (
                "Responsibilities",
                [
                    (
                        "Build Python services and deploy Docker containers",
                        "duty",
                        "na",
                        "stated",
                        "Assigned work implies Python and Docker capability,"
                        " no prior experience policy.",
                        None,
                    ),
                    (
                        "Review API security and document findings",
                        "duty",
                        "na",
                        "stated",
                        "Two work actions, not applicant prerequisites.",
                        None,
                    ),
                ],
            ),
            (
                "Working Conditions",
                [
                    (
                        "Hybrid work three days per week",
                        "arrangement",
                        "na",
                        "stated",
                        "Work location schedule, not technical qualification.",
                        None,
                    ),
                ],
            ),
        ],
    ),
    (
        "en-security",
        "en",
        [
            (
                "Required Qualifications",
                [
                    (
                        "A security certificate or equivalent practical knowledge is required",
                        "qualification",
                        "required",
                        "explicit_required_either_or",
                        "Either credential or equivalent knowledge"
                        " satisfies this clause, not both.",
                        ["A security certificate", "equivalent practical knowledge"],
                    ),
                    (
                        "Knowledge of Linux is required",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Explicit knowledge requirement, no paid years.",
                        None,
                    ),
                    (
                        "Experience with tools such as EDR or SIEM is preferred",
                        "qualification",
                        "preferred",
                        "bonus_examples_or",
                        "Illustrative tools under preference, not formal alternatives.",
                        None,
                    ),
                ],
            ),
            (
                "Responsibilities",
                [
                    (
                        "Investigate EDR alerts",
                        "duty",
                        "na",
                        "stated",
                        "Duty may imply EDR capability, not previous paid EDR experience.",
                        None,
                    ),
                    (
                        "Work with incident responders",
                        "duty",
                        "na",
                        "stated",
                        "Assigned collaboration is work, not a separate applicant trait.",
                        None,
                    ),
                ],
            ),
            (
                "Employment Conditions",
                [
                    (
                        "Night shifts are required",
                        "arrangement",
                        "na",
                        "stated",
                        "Required schedule is not an applicant skill.",
                        None,
                    ),
                ],
            ),
        ],
    ),
    (
        "en-ambiguous",
        "en",
        [
            (
                "Technical Skills",
                [
                    (
                        "Kubernetes or similar orchestration tools",
                        "qualification",
                        "unresolved",
                        "required_section_similar_options",
                        "Examples/equivalence are not a formal eligibility gate;"
                        " strength unspecified.",
                        None,
                    ),
                    (
                        "Cloud or platform background",
                        "qualification",
                        "unresolved",
                        "ambiguous_or",
                        "Unclear whether either experience is sufficient, no formal rule.",
                        None,
                    ),
                    (
                        "Curiosity and willingness to learn",
                        "behavior",
                        "stated",
                        "stated",
                        "Personal disposition, not a specific qualification.",
                        None,
                    ),
                ],
            ),
            (
                "Must Have",
                [
                    (
                        "Either a relevant degree or two years of equivalent experience",
                        "qualification",
                        "required",
                        "explicit_eligibility_or",
                        "Explicit alternative routes governed by mandatory heading.",
                        ["a relevant degree", "two years of equivalent experience"],
                    ),
                ],
            ),
            (
                "Duties",
                [
                    (
                        "Develop an LLM feature using RAG",
                        "duty",
                        "na",
                        "stated",
                        "LLM and RAG work hints, not mandatory prior experience.",
                        None,
                    ),
                ],
            ),
            (
                "Benefits",
                [
                    (
                        "Flexible working hours",
                        "arrangement",
                        "na",
                        "stated",
                        "Employment arrangement even under benefits.",
                        None,
                    ),
                ],
            ),
        ],
    ),
    (
        "fa-platform",
        "fa",
        [
            (
                "مهارت‌های ضروری",
                [
                    (
                        "تسلط بر Python",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Mandatory heading supplies strength, not paid experience.",
                        None,
                    ),
                    (
                        "آشنایی با Docker مزیت محسوب می‌شود",
                        "qualification",
                        "preferred",
                        "explicit_preferred",
                        "Explicit advantage, not mandatory.",
                        None,
                    ),
                    (
                        "داشتن مدرک دانشگاهی الزامی نیست",
                        "qualification",
                        "nonrequired",
                        "explicit_not_required",
                        "Explicit nonrequirement.",
                        None,
                    ),
                    (
                        "روحیه کار تیمی",
                        "behavior",
                        "stated",
                        "stated",
                        "Personal/team behavior, not technical experience.",
                        None,
                    ),
                ],
            ),
            (
                "وظایف اصلی",
                [
                    (
                        "توسعه سرویس‌های Python و API",
                        "duty",
                        "na",
                        "stated",
                        "Assigned Python/API development implies capability only.",
                        None,
                    ),
                    (
                        "مستندسازی و بررسی خطاها",
                        "duty",
                        "na",
                        "stated",
                        "Explicit assigned work.",
                        None,
                    ),
                ],
            ),
            (
                "شرایط کاری",
                [
                    ("کار به صورت هیبرید", "arrangement", "na", "stated", "Workplace mode.", None),
                ],
            ),
        ],
    ),
    (
        "fa-security",
        "fa",
        [
            (
                "شرایط احراز:",
                [
                    (
                        "داشتن گواهینامه یا دانش معادل الزامی است",
                        "qualification",
                        "required",
                        "explicit_required_either_or",
                        "Certificate or equivalent knowledge, not conjunctive.",
                        ["گواهینامه", "دانش معادل"],
                    ),
                    (
                        "حداقل دو سال سابقه در امنیت",
                        "qualification",
                        "required",
                        "explicit_required",
                        "Explicit minimum experience.",
                        None,
                    ),
                    (
                        "آشنایی با ابزارهایی مانند EDR یا SIEM مزیت محسوب می‌شود",
                        "qualification",
                        "preferred",
                        "bonus_examples_or",
                        "Example tools within optional familiarity.",
                        None,
                    ),
                ],
            ),
            (
                "مسئولیت‌های اصلی:",
                [
                    (
                        "تحلیل هشدارهای EDR",
                        "duty",
                        "na",
                        "stated",
                        "EDR analysis is work, not prior experience.",
                        None,
                    ),
                    (
                        "همکاری با تیم پاسخ به رخداد",
                        "duty",
                        "na",
                        "stated",
                        "Collaboration described as assigned work.",
                        None,
                    ),
                ],
            ),
            (
                "شرایط و ساعت کاری",
                [
                    (
                        "حضور در شیفت شب الزامی است",
                        "arrangement",
                        "na",
                        "stated",
                        "Mandatory shift is an employment condition.",
                        None,
                    ),
                ],
            ),
        ],
    ),
    (
        "fa-ambiguous",
        "fa",
        [
            (
                "مهارت‌ها",
                [
                    (
                        "آشنایی با Kubernetes یا ابزارهای مشابه",
                        "qualification",
                        "unresolved",
                        "required_section_similar_options",
                        "Comparable tools, not formal eligibility alternatives.",
                        None,
                    ),
                    (
                        "سابقه در حوزه شبکه یا امنیت",
                        "qualification",
                        "unresolved",
                        "ambiguous_or",
                        "Scope and mandatory strength unspecified.",
                        None,
                    ),
                    (
                        "علاقه‌مند به یادگیری",
                        "behavior",
                        "stated",
                        "stated",
                        "Interest in learning is behavior.",
                        None,
                    ),
                ],
            ),
            (
                "مهارت‌های ضروری",
                [
                    (
                        "داشتن مدرک مرتبط یا حداقل دو سال تجربه معادل",
                        "qualification",
                        "required",
                        "explicit_eligibility_or",
                        "Two alternatives under mandatory heading, no AND.",
                        ["مدرک مرتبط", "حداقل دو سال تجربه معادل"],
                    ),
                ],
            ),
            (
                "وظایف اصلی",
                [
                    (
                        "پیاده‌سازی سامانه LLM با RAG",
                        "duty",
                        "na",
                        "stated",
                        "Work implies technical capability only.",
                        None,
                    ),
                ],
            ),
            (
                "مزایا",
                [
                    (
                        "ساعت کاری منعطف",
                        "arrangement",
                        "na",
                        "stated",
                        "Work arrangement under benefits.",
                        None,
                    ),
                ],
            ),
        ],
    ),
]
