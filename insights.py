"""
insights.py
-----------
Extracts evidence-based customer insights and practical business
recommendations strictly from the analyzed review data.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Tuple


STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can", "could", "couldn't", "did",
    "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during", "each",
    "even", "ever", "every", "few", "for", "from", "further", "get", "gets", "got",
    "had", "hadn't", "has", "hasn't", "have", "haven't", "having", "he", "her",
    "here", "hers", "herself", "him", "himself", "his", "how", "i", "i'm", "i've",
    "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself", "just",
    "kept", "like", "made", "make", "many", "may", "me", "might", "more", "most",
    "much", "must", "my", "myself", "no", "nor", "not", "now", "of", "off", "on",
    "once", "one", "only", "or", "other", "our", "ours", "ourselves", "out", "over",
    "own", "really", "same", "she", "should", "shouldn't", "so", "some", "still",
    "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves",
    "then", "there", "these", "they", "this", "those", "through", "to", "too",
    "twice", "under", "until", "up", "us", "very", "was", "wasn't", "we", "were",
    "weren't", "what", "when", "where", "which", "while", "who", "whom", "why",
    "will", "with", "won't", "would", "wouldn't", "you", "your", "yours", "yourself",
    "also", "used", "using", "use", "took", "take", "well", "way", "around",
}

THEME_RULES: List[Dict[str, Any]] = [
    {
        "name": "Customer Support",
        "keywords": [
            "support", "agent", "agents", "representative", "representatives",
            "ticket", "tickets", "chat", "reply", "response", "helpdesk", "staff",
            "customer care", "customer service", "follow-up", "phone support",
        ],
        "complaint_label": "Slow response times, generic replies, or limited support availability",
        "strength_label": "Responsive, polite, and solution-oriented customer support",
        "improvement_area": "Support SLA turnaround, live chat coverage, and personalized ticket resolution",
        "actions": [
            "Set automated SLA alerts so urgent tickets receive a personalized first response within 4 business hours.",
            "Replace copy-pasted template replies with guided troubleshooting checklists tailored to the customer's issue.",
            "Expand live chat or callback coverage across overlapping time zones if international users report offline hours.",
        ],
    },
    {
        "name": "Pricing & Billing",
        "keywords": [
            "price", "pricing", "cost", "fee", "fees", "charge", "charged",
            "billing", "invoice", "refund", "subscription", "cancel", "canceling",
            "renewal", "trial", "discount", "expensive", "value", "plan", "credit card",
        ],
        "complaint_label": "Unexpected renewal charges, billing errors, or friction when canceling",
        "strength_label": "Transparent pricing, clear invoicing, and strong perceived value",
        "improvement_area": "Billing transparency, renewal reminders, and self-serve cancellation/refund speed",
        "actions": [
            "Send clear email reminders 7 days before trial expiration or automatic subscription renewal.",
            "Simplify the self-serve cancellation flow and remove hidden fee surprises from checkout and plan pages.",
            "Audit duplicate-charge edge cases and establish a fast-track 24-hour refund confirmation workflow.",
        ],
    },
    {
        "name": "Delivery & Fulfillment",
        "keywords": [
            "delivery", "shipping", "shipped", "shipment", "package", "packaging",
            "arrived", "tracking", "delayed", "delay", "express", "sku", "replacement",
            "order",
        ],
        "complaint_label": "Delayed shipments, missing tracking updates, or fulfillment errors",
        "strength_label": "Early or on-time delivery, eco-friendly packaging, and accurate tracking",
        "improvement_area": "Carrier tracking notifications, warehouse SKU verification, and shipping timelines",
        "actions": [
            "Trigger proactive SMS/email tracking alerts whenever a shipment leaves the warehouse or experiences carrier delays.",
            "Add barcode scan verification before dispatch to prevent wrong-item or wrong-SKU shipments.",
            "Offer expedited replacement dispatch for fulfillment errors so customers do not wait a full week.",
        ],
    },
    {
        "name": "App & Dashboard UX",
        "keywords": [
            "dashboard", "interface", "ui", "ux", "layout", "navigation", "sidebar",
            "filter", "filters", "search", "chart", "charts", "mobile", "screen",
            "screens", "responsive", "upload", "export", "exporting", "design",
            "clean", "intuitive", "typography",
        ],
        "complaint_label": "Mobile layout glitches, overlapping chart labels, or confusing upload/export states",
        "strength_label": "Clean dashboard layout, intuitive filters, and fast visual navigation",
        "improvement_area": "Mobile responsiveness, large-file upload feedback, and chart layout spacing",
        "actions": [
            "Test responsive breakpoints on mobile viewports to fix overlapping chart tooltips and legend collisions.",
            "Add clear progress indicators and actionable error messages during large CSV/Excel file uploads.",
            "Streamline export actions across browsers (including Safari) to prevent silent UI freezes.",
        ],
    },
    {
        "name": "Reliability & Performance",
        "keywords": [
            "slow", "slowly", "crash", "crashes", "froze", "freeze", "bug", "bugs",
            "error", "timeout", "timeouts", "failed", "fail", "broken", "breaks",
            "expired", "loading", "loads", "fast", "instant", "reliable",
        ],
        "complaint_label": "Slow page loads, session timeouts, export crashes, or expired links",
        "strength_label": "Fast response times and dependable day-to-day platform stability",
        "improvement_area": "Page load optimization, session timeout resilience, and cross-browser error handling",
        "actions": [
            "Profile slow queries and optimize large-dataset export endpoints with streaming responses.",
            "Preserve form drafts in browser storage or extend session timeouts during peak hours to avoid lost user input.",
            "Extend password-reset and verification token expiration windows and monitor notification delivery latency.",
        ],
    },
    {
        "name": "Onboarding & Documentation",
        "keywords": [
            "onboarding", "setup", "checklist", "guide", "guided", "walkthrough",
            "documentation", "docs", "tutorial", "training", "signup", "import",
            "imported", "formatting", "examples", "confusing",
        ],
        "complaint_label": "Unclear CSV/Excel formatting guidance and confusing initial setup steps",
        "strength_label": "Frictionless signup, helpful walkthroughs, and fast team onboarding",
        "improvement_area": "Spreadsheet formatting documentation, sample templates, and guided setup",
        "actions": [
            "Provide downloadable sample CSV/Excel templates directly alongside the upload instructions.",
            "Add inline column-mapping hints and concrete formatting examples in the documentation.",
            "Keep interactive setup checklists and short walkthrough videos prominent for new users.",
        ],
    },
    {
        "name": "Product Quality & Analytics",
        "keywords": [
            "analytics", "accuracy", "accurate", "report", "reports", "reporting",
            "sentiment", "insights", "feature", "features", "platform", "tool",
            "software", "quality", "data",
        ],
        "complaint_label": "Gaps in core product quality, accuracy, or expected reporting capabilities",
        "strength_label": "Accurate sentiment analytics, time-saving reports, and high product quality",
        "improvement_area": "Core reporting reliability and high-impact product capabilities",
        "actions": [
            "Benchmark sentiment classification and analytics outputs regularly against manual customer audits.",
            "Highlight time-saving reporting workflows in product messaging and gather feedback on power-user shortcuts.",
        ],
    },
]


def _tokenize(text: str) -> List[str]:
    """Extract lowercase alphabetic tokens (length >= 3) excluding stopwords."""
    raw_tokens = re.findall(r"[a-zA-Z]{3,}", text.lower())
    return [tok for tok in raw_tokens if tok not in STOPWORDS]


def _extract_keywords_and_bigrams(
    reviews: List[Dict[str, Any]],
    limit: int = 12,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Count top unigram keywords and 2-word phrases across a subset of reviews.
    Returns (top_keywords, top_bigrams).
    """
    unigram_counts: Counter = Counter()
    bigram_counts: Counter = Counter()

    for rev in reviews:
        tokens = _tokenize(rev["review_text"])
        # Count unique terms per review so one long review does not skew frequency artificially
        unique_unigrams = set(tokens)
        unigram_counts.update(unique_unigrams)

        bigrams = {
            f"{tokens[i]} {tokens[i + 1]}"
            for i in range(len(tokens) - 1)
            if tokens[i] != tokens[i + 1]
        }
        bigram_counts.update(bigrams)

    top_keywords = [
        {"word": word, "count": count}
        for word, count in unigram_counts.most_common(limit)
    ]
    top_bigrams = [
        {"phrase": phrase, "count": count}
        for phrase, count in bigram_counts.most_common(limit)
        if count >= 2
    ]
    # If dataset is small and no bigram repeats >=2 times, surface top 1-count bigrams up to 6
    if not top_bigrams and bigram_counts:
        top_bigrams = [
            {"phrase": phrase, "count": count}
            for phrase, count in bigram_counts.most_common(min(6, limit))
        ]

    return top_keywords, top_bigrams


def _matches_theme(text_lower: str, keywords: List[str]) -> bool:
    """Return True if any theme keyword matches on word boundaries in text_lower."""
    for kw in keywords:
        pattern = r"\b" + re.escape(kw) + r"\b"
        if re.search(pattern, text_lower):
            return True
    return False


def _matched_terms_in_reviews(reviews: List[Dict[str, Any]], keywords: List[str]) -> List[str]:
    """Return the specific theme keywords that actually appeared in the given reviews."""
    counts: Counter = Counter()
    for rev in reviews:
        text_lower = rev["review_text"].lower()
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw) + r"\b", text_lower):
                counts[kw] += 1
    return [kw for kw, _ in counts.most_common(5)]


def extract_customer_insights(reviews: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Derive complaints, appreciated services, positive/negative keywords,
    and areas requiring improvement strictly from the uploaded reviews.
    """
    positive_reviews = [r for r in reviews if r["sentiment"] == "Positive"]
    negative_reviews = [r for r in reviews if r["sentiment"] == "Negative"]
    neutral_reviews = [r for r in reviews if r["sentiment"] == "Neutral"]

    pos_keywords, pos_phrases = _extract_keywords_and_bigrams(positive_reviews, limit=12)
    neg_keywords, neg_phrases = _extract_keywords_and_bigrams(negative_reviews, limit=12)

    theme_breakdown: List[Dict[str, Any]] = []
    complaints: List[Dict[str, Any]] = []
    appreciated_services: List[Dict[str, Any]] = []
    improvement_areas: List[Dict[str, Any]] = []

    for rule in THEME_RULES:
        matched_pos = [
            r for r in positive_reviews
            if _matches_theme(r["review_text"].lower(), rule["keywords"])
        ]
        matched_neg = [
            r for r in negative_reviews
            if _matches_theme(r["review_text"].lower(), rule["keywords"])
        ]
        matched_neu = [
            r for r in neutral_reviews
            if _matches_theme(r["review_text"].lower(), rule["keywords"])
        ]

        total_mentions = len(matched_pos) + len(matched_neg) + len(matched_neu)
        if total_mentions == 0:
            # Never report themes that do not exist in the uploaded data
            continue

        pos_count = len(matched_pos)
        neg_count = len(matched_neg)
        neu_count = len(matched_neu)
        neg_rate = round((neg_count / total_mentions) * 100, 1)
        pos_rate = round((pos_count / total_mentions) * 100, 1)

        theme_breakdown.append({
            "theme": rule["name"],
            "total_mentions": total_mentions,
            "positive_mentions": pos_count,
            "negative_mentions": neg_count,
            "neutral_mentions": neu_count,
            "negative_rate": neg_rate,
            "positive_rate": pos_rate,
        })

        if neg_count > 0:
            sorted_neg = sorted(matched_neg, key=lambda r: r["compound"])
            evidence_terms = _matched_terms_in_reviews(matched_neg, rule["keywords"])
            complaints.append({
                "theme": rule["name"],
                "summary": rule["complaint_label"],
                "count": neg_count,
                "share_of_negative_pct": round(
                    (neg_count / len(negative_reviews)) * 100, 1
                ) if negative_reviews else 0.0,
                "keywords": evidence_terms,
                "sample_reviews": [
                    {
                        "row_number": r["row_number"],
                        "text": r["review_text"],
                        "compound": r["compound"],
                    }
                    for r in sorted_neg[:2]
                ],
                "_actions": rule["actions"],
                "_improvement_area": rule["improvement_area"],
                "_neg_rate": neg_rate,
            })

            improvement_areas.append({
                "area": rule["name"],
                "focus": rule["improvement_area"],
                "negative_mentions": neg_count,
                "total_mentions": total_mentions,
                "negative_rate": neg_rate,
                "severity": (
                    "High" if (neg_count >= 3 or neg_rate >= 50.0)
                    else "Medium"
                ),
            })

        if pos_count > 0:
            sorted_pos = sorted(matched_pos, key=lambda r: r["compound"], reverse=True)
            evidence_terms = _matched_terms_in_reviews(matched_pos, rule["keywords"])
            appreciated_services.append({
                "theme": rule["name"],
                "summary": rule["strength_label"],
                "count": pos_count,
                "share_of_positive_pct": round(
                    (pos_count / len(positive_reviews)) * 100, 1
                ) if positive_reviews else 0.0,
                "keywords": evidence_terms,
                "sample_reviews": [
                    {
                        "row_number": r["row_number"],
                        "text": r["review_text"],
                        "compound": r["compound"],
                    }
                    for r in sorted_pos[:2]
                ],
            })

    # Fallback: if negative reviews exist that didn't match predefined themes,
    # surface actual uncategorized negative reviews directly from the text.
    categorized_neg_rows = {
        sr["row_number"]
        for c in complaints
        for sr in c["sample_reviews"]
    }
    if negative_reviews and not complaints:
        sorted_neg = sorted(negative_reviews, key=lambda r: r["compound"])
        top_terms = [kw["word"] for kw in neg_keywords[:5]]
        complaints.append({
            "theme": "General Customer Pain Points",
            "summary": "Negative sentiment detected in uploaded customer feedback",
            "count": len(negative_reviews),
            "share_of_negative_pct": 100.0,
            "keywords": top_terms,
            "sample_reviews": [
                {
                    "row_number": r["row_number"],
                    "text": r["review_text"],
                    "compound": r["compound"],
                }
                for r in sorted_neg[:3]
            ],
            "_actions": [
                "Review the flagged negative comments directly and tag root causes by product or service stage.",
                "Follow up with affected customers where contact details exist to resolve open issues.",
            ],
            "_improvement_area": "Issues raised in negative customer comments",
            "_neg_rate": round((len(negative_reviews) / len(reviews)) * 100, 1),
        })
        improvement_areas.append({
            "area": "General Customer Pain Points",
            "focus": f"Recurring negative feedback terms: {', '.join(top_terms) if top_terms else 'see flagged reviews'}",
            "negative_mentions": len(negative_reviews),
            "total_mentions": len(reviews),
            "negative_rate": round((len(negative_reviews) / len(reviews)) * 100, 1),
            "severity": "High" if len(negative_reviews) >= 3 else "Medium",
        })

    if positive_reviews and not appreciated_services:
        sorted_pos = sorted(positive_reviews, key=lambda r: r["compound"], reverse=True)
        appreciated_services.append({
            "theme": "General Customer Satisfaction",
            "summary": "Positive sentiment observed across customer feedback",
            "count": len(positive_reviews),
            "share_of_positive_pct": 100.0,
            "keywords": [kw["word"] for kw in pos_keywords[:5]],
            "sample_reviews": [
                {
                    "row_number": r["row_number"],
                    "text": r["review_text"],
                    "compound": r["compound"],
                }
                for r in sorted_pos[:3]
            ],
        })

    complaints.sort(key=lambda x: (x["count"], x["share_of_negative_pct"]), reverse=True)
    appreciated_services.sort(key=lambda x: (x["count"], x["share_of_positive_pct"]), reverse=True)
    improvement_areas.sort(key=lambda x: (x["negative_mentions"], x["negative_rate"]), reverse=True)
    theme_breakdown.sort(key=lambda x: x["total_mentions"], reverse=True)

    recommendations = _build_recommendations(
        reviews=reviews,
        positive_reviews=positive_reviews,
        negative_reviews=negative_reviews,
        complaints=complaints,
        appreciated_services=appreciated_services,
        neg_keywords=neg_keywords,
        pos_keywords=pos_keywords,
    )

    # Strip internal helper keys from complaints before returning JSON
    clean_complaints = [
        {k: v for k, v in item.items() if not k.startswith("_")}
        for item in complaints
    ]

    return {
        "common_complaints": clean_complaints,
        "appreciated_services": appreciated_services,
        "positive_keywords": pos_keywords,
        "negative_keywords": neg_keywords,
        "positive_phrases": pos_phrases,
        "negative_phrases": neg_phrases,
        "improvement_areas": improvement_areas,
        "theme_breakdown": theme_breakdown,
        "recommendations": recommendations,
    }


def _build_recommendations(
    reviews: List[Dict[str, Any]],
    positive_reviews: List[Dict[str, Any]],
    negative_reviews: List[Dict[str, Any]],
    complaints: List[Dict[str, Any]],
    appreciated_services: List[Dict[str, Any]],
    neg_keywords: List[Dict[str, Any]],
    pos_keywords: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Generate practical, evidence-backed recommendations strictly anchored to
    themes and keywords detected in the uploaded reviews.
    """
    recommendations: List[Dict[str, Any]] = []

    if not negative_reviews:
        top_pos = ", ".join(kw["word"] for kw in pos_keywords[:5]) or "positive feedback"
        top_theme = appreciated_services[0]["theme"] if appreciated_services else "Customer Experience"
        recommendations.append({
            "id": "REC-1",
            "priority": "Maintain",
            "theme": top_theme,
            "title": "Protect and Amplify Top-Rated Strengths",
            "evidence": (
                f"0 negative reviews were found out of {len(reviews)} analyzed reviews "
                f"({len(positive_reviews)} positive). Frequent positive keywords: {top_pos}."
            ),
            "sample_quote": (
                appreciated_services[0]["sample_reviews"][0]["text"]
                if appreciated_services and appreciated_services[0]["sample_reviews"]
                else ""
            ),
            "action_steps": [
                "Feature verified positive customer quotes in onboarding and marketing materials.",
                "Monitor neutral feedback closely to convert passive users into promoters.",
            ],
        })
        return recommendations

    for idx, comp in enumerate(complaints[:5], start=1):
        count = comp["count"]
        share = comp["share_of_negative_pct"]
        neg_rate = comp.get("_neg_rate", 0.0)
        kw_list = ", ".join(comp["keywords"]) if comp["keywords"] else (
            ", ".join(k["word"] for k in neg_keywords[:4])
        )
        priority = "High" if (count >= 2 and (share >= 20.0 or neg_rate >= 45.0)) else "Medium"

        sample_quote = (
            comp["sample_reviews"][0]["text"]
            if comp["sample_reviews"]
            else ""
        )

        recommendations.append({
            "id": f"REC-{idx}",
            "priority": priority,
            "theme": comp["theme"],
            "title": f"Improve {comp['theme']}",
            "evidence": (
                f"Detected in {count} negative review{'s' if count != 1 else ''} "
                f"({share}% of all negative feedback, {neg_rate}% negative rate within this theme). "
                f"Observed terms: {kw_list}."
            ),
            "sample_quote": sample_quote,
            "action_steps": comp["_actions"],
        })

    if appreciated_services:
        best = appreciated_services[0]
        kw_str = ", ".join(best["keywords"]) if best["keywords"] else (
            ", ".join(k["word"] for k in pos_keywords[:4])
        )
        recommendations.append({
            "id": f"REC-{len(recommendations) + 1}",
            "priority": "Strength",
            "theme": best["theme"],
            "title": f"Leverage Strength in {best['theme']}",
            "evidence": (
                f"Mentioned positively in {best['count']} review{'s' if best['count'] != 1 else ''} "
                f"({best['share_of_positive_pct']}% of positive feedback). "
                f"Observed terms: {kw_str}."
            ),
            "sample_quote": (
                best["sample_reviews"][0]["text"]
                if best["sample_reviews"]
                else ""
            ),
            "action_steps": [
                f"Highlight {best['theme'].lower()} performance in customer case studies and retention campaigns.",
                "Document internal best practices from this area and replicate them across lower-scoring themes.",
            ],
        })

    return recommendations
