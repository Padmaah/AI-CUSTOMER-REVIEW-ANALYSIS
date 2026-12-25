"""
insights.py
-----------
Domain-adaptive topic discovery, complaint ranking, and evidence-backed
improvement recommendations for Version 2.

Works for ANY business type (hospitals, training institutes, restaurants,
retail, SaaS, etc.) and handles English, Tamil, and Thanglish reviews.
Never relies solely on a fixed SaaS keyword list — discovers recurring
topics directly from the uploaded reviews.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple


# Multilingual stopwords (English + Thanglish fillers + Tamil fillers)
STOPWORDS = {
    # English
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
    "also", "used", "using", "use", "took", "take", "well", "way", "around", "day",
    "days", "went", "came", "come", "going", "good", "great", "bad", "best", "worst",
    "nice", "awesome", "poor", "terrible", "horrible", "amazing", "excellent",
    "happy", "sad", "overall", "experience", "service", "services", "visit",
    "visited", "place", "time", "times", "thing", "things", "feel", "felt", "give",
    "given", "always", "never", "need", "needed", "needs", "want", "wanted", "lot",
    "bit", "please", "thank", "thanks", "highly", "recommend", "recommended",
    "definitely", "total", "totally", "actually", "literally", "almost", "since",
    "told", "asked", "said", "called", "back", "hours", "hour", "mins", "minutes",
    "week", "weeks", "month", "months", "year", "years", "today", "yesterday",
    "everything", "anything", "nothing", "everyone", "someone", "anyone",
    # Thanglish fillers & sentiment-only words (not topics!)
    "romba", "nalla", "nallaa", "nallaruku", "nallarukku", "iruku", "irukku",
    "irundhuchu", "irundhadhu", "irundha", "illa", "illai", "ille", "aana",
    "aanal", "aanaa", "ana", "sema", "semma", "super", "supera", "superaa",
    "mokka", "mokkai", "mosam", "mosama", "mosamaa", "kashtam", "kaduppu",
    "kodumai", "kuppai", "tharam", "tharamana", "arpudham", "arputham",
    "sirappu", "sirandhadhu", "migavum", "mika", "konjam", "nandri", "vanakkam",
    "vanthuchu", "vandhuchu", "varala", "varla", "pogala", "poiduchu", "poitu",
    "panna", "pannanga", "panranga", "pannunen", "paathanga", "paathen",
    "solra", "solla", "sonnanga", "kudukka", "kodukkala", "kedaikala",
    "mudiyala", "mudila", "aagala", "aagudhu", "aachu", "theriyala", "theriyum",
    "pudikkala", "pidikala", "pidikkala", "pidichiruku", "pidichirukku",
    "sari", "seri", "sarila", "serila", "unga", "enga", "naan", "naanga",
    "neenga", "idhu", "adhu", "ella", "ellam", "dhan", "thaan", "kooda",
    "venum", "vena", "vendam", "paaka", "keka", "oru", "rendu", "vera",
    "level", "waste", "westu", "wastu", "worth", "worthu", "paisa", "vasool",
    "innaiku", "nethu", "naalaiku", "marubadiyum", "pathi", "panni", "aachu",
    "kettu", "seiyala", "seiranga", "sollunga", "thappa", "thappu", "ketta",
    "rombaa", "arumai", "santhosham", "sandhosham",
    # Tamil script fillers
    "ரொம்ப", "மிகவும்", "மிக", "நல்ல", "நல்லா", "நன்று", "நன்றி", "இருக்கு", "இல்லை",
    "இல்ல", "இருந்தது", "ஆனால்", "ஆனா", "சூப்பர்", "மோசம்", "மோசமான", "சரி",
    "கொஞ்சம்", "என்", "எங்கள்", "அவர்கள்", "இந்த", "அந்த", "ஒரு", "மற்றும்",
    "ஆகும்", "இருந்தாலும்", "மகிழ்ச்சி", "வேஸ்ட்", "சிறப்பு", "அற்புதம்",
    "சரியில்லை", "பிடிக்கவில்லை", "பிடிக்கல", "இருந்தன", "செய்தார்கள்",
    "பார்த்தார்கள்", "எல்லாம்", "போது", "அங்கே", "இங்கே", "இதை", "அதை",
}

# Broad, cross-industry concept clusters (NOT restricted to SaaS — used as clean
# labels when matched; ANY other recurring dataset-specific terms become their own
# dynamically discovered topics automatically!).
CROSS_INDUSTRY_CONCEPTS: List[Dict[str, Any]] = [
    # --- Healthcare / Hospital ---
    {
        "topic": "Doctors & Clinical Care",
        "domain": "Healthcare",
        "keywords": [
            "doctor", "doctors", "dr", "physician", "specialist", "surgeon",
            "treatment", "diagnosis", "checkup", "consultation", "care",
            "maruthuvar", "maruthuvam", "டாக்டர்", "மருத்துவர்", "சிகிச்சை", "கவனிப்பு",
        ],
        "actions": [
            "Standardize consultation checklists so doctors clearly explain diagnosis, medication, and follow-up timelines.",
            "Track patient feedback per department/doctor to replicate empathetic communication practices across shifts.",
        ],
    },
    {
        "topic": "Nursing & Patient Support",
        "domain": "Healthcare",
        "keywords": [
            "nurse", "nurses", "nursing", "ward", "bedside", "attender",
            "emergency", "icu", "ambulance", "admission", "discharge",
            "நர்ஸ்", "செவிலியர்", "வார்டு", "அவசர",
        ],
        "actions": [
            "Review nurse-to-patient ratios during peak shifts and streamline discharge handoff steps.",
            "Introduce hourly bedside check-ins for admitted patients to catch comfort or medication concerns early.",
        ],
    },
    {
        "topic": "Pharmacy & Lab Reports",
        "domain": "Healthcare",
        "keywords": [
            "pharmacy", "medicine", "medicines", "tablet", "lab", "blood",
            "scan", "xray", "x-ray", "mri", "test", "report", "sample",
            "மருந்து", "மருந்தகம்", "பரிசோதனை", "ரிப்போர்ட்", "ஸ்கேன்",
        ],
        "actions": [
            "Send automated SMS/WhatsApp alerts as soon as lab or scan reports are ready for download.",
            "Stock high-demand prescribed medicines proactively and open a fast-track counter for repeat prescriptions.",
        ],
    },
    # --- Education / Training Institute ---
    {
        "topic": "Trainers & Teaching Quality",
        "domain": "Education",
        "keywords": [
            "trainer", "trainers", "faculty", "teacher", "teachers", "instructor",
            "mentor", "mentors", "tutor", "teaching", "explain", "explained",
            "explanation", "doubt", "doubts", "lecture", "class", "classes",
            "ஆசிரியர்", "பயிற்சியாளர்", "வகுப்பு", "சந்தேகம்",
        ],
        "actions": [
            "Schedule dedicated weekly doubt-clearing clinics and collect anonymous mid-batch trainer feedback.",
            "Pair theoretical sessions with live real-world walkthroughs so learners stay engaged.",
        ],
    },
    {
        "topic": "Curriculum & Course Content",
        "domain": "Education",
        "keywords": [
            "course", "courses", "syllabus", "curriculum", "material", "materials",
            "notes", "module", "modules", "project", "projects", "assignment",
            "assignments", "practical", "hands-on", "recording", "recordings", "lms",
            "பாடம்", "பாடத்திட்டம்", "பயிற்சி", "நோட்ஸ்",
        ],
        "actions": [
            "Refresh outdated modules quarterly with hands-on mini-projects aligned to current industry tools.",
            "Provide downloadable notes, recorded sessions, and step-by-step practice exercises in one portal.",
        ],
    },
    {
        "topic": "Placements & Career Support",
        "domain": "Education",
        "keywords": [
            "placement", "placements", "job", "jobs", "interview", "interviews",
            "resume", "career", "internship", "internships", "mock", "certificate",
            "certification", "hr", "company", "companies",
            "வேலை", "நேர்காணல்", "சான்றிதழ்",
        ],
        "actions": [
            "Add structured mock interviews, resume clinics, and transparent weekly placement drive trackers.",
            "Set clear eligibility expectations during enrollment so students know exact placement milestones.",
        ],
    },
    {
        "topic": "Batch Schedule & Classrooms",
        "domain": "Education",
        "keywords": [
            "batch", "batches", "timing", "timings", "schedule", "classroom",
            "classrooms", "projector", "ac", "wifi", "computer", "system",
            "laptop", "online", "offline", "hybrid", "batchmate", "student", "students",
        ],
        "actions": [
            "Verify classroom AV, Wi-Fi, and lab systems 15 minutes before every batch starts.",
            "Publish batch calendars in advance and notify learners early about any rescheduled sessions.",
        ],
    },
    # --- General Cross-Industry Operations ---
    {
        "topic": "Waiting Time & Delays",
        "domain": "General",
        "keywords": [
            "wait", "waiting", "waited", "delay", "delayed", "delays", "late",
            "queue", "line", "token", "appointment", "slow", "neram", "tamaatham",
            "தாமதம்", "காத்திருப்பு", "காத்திருக்க", "நேரம்", "லேட்",
        ],
        "actions": [
            "Introduce live queue/token status updates and stagger peak-hour appointments or service slots.",
            "Define a maximum target wait-time SLA and notify customers proactively when delays exceed 15 minutes.",
        ],
    },
    {
        "topic": "Pricing, Fees & Billing",
        "domain": "General",
        "keywords": [
            "price", "pricing", "fee", "fees", "cost", "costly", "expensive",
            "charge", "charges", "charged", "billing", "bill", "invoice", "refund",
            "payment", "subscription", "renewal", "discount", "installment", "emi",
            "cash", "card", "upi", "kattanam", "கட்டணம்", "பில்", "பணம்", "விலை",
        ],
        "actions": [
            "Publish transparent all-inclusive fee/billing sheets upfront to eliminate surprise or hidden charges.",
            "Speed up refund approvals and send automated receipts with itemized breakdowns.",
        ],
    },
    {
        "topic": "Staff Behavior & Reception",
        "domain": "General",
        "keywords": [
            "staff", "reception", "receptionist", "front desk", "desk", "coordinator",
            "counsellor", "counselor", "admin", "management", "polite", "rude",
            "friendly", "helpful", "behavior", "behaviour", "attitude", "respect",
            "maryadhai", "மரியாதை", "ஊழியர்கள்", "ரிசப்ஷன்",
        ],
        "actions": [
            "Run monthly front-desk hospitality and empathy coaching focused on peak-hour pressure.",
            "Recognize staff members frequently praised by customers to reinforce polite, helpful conduct.",
        ],
    },
    {
        "topic": "Cleanliness & Facilities",
        "domain": "General",
        "keywords": [
            "clean", "cleanliness", "hygiene", "hygienic", "unhygienic", "dirty",
            "washroom", "washrooms", "restroom", "toilet", "room", "rooms", "smell",
            "ambience", "ambiance", "seating", "chair", "water", "ventilation",
            "sutham", "azhukku", "asuttam", "சுத்தம்", "அழுக்கு", "அசுத்தம்", "கழிவறை",
        ],
        "actions": [
            "Set scheduled hourly housekeeping checks for washrooms, waiting areas, and shared rooms.",
            "Keep visible sanitation sign-off logs and fix air-conditioning or seating complaints promptly.",
        ],
    },
    {
        "topic": "Communication & Support",
        "domain": "General",
        "keywords": [
            "support", "response", "reply", "replies", "callback", "phone", "call",
            "calls", "email", "whatsapp", "chat", "ticket", "follow", "followup",
            "communication", "update", "updates", "helpdesk", "customer care",
            "தொடர்பு", "பதில்", "அழைப்பு",
        ],
        "actions": [
            "Set a clear first-response target (under 4 business hours) for calls, WhatsApp, and tickets.",
            "Replace generic template answers with specific next steps and confirmed follow-up dates.",
        ],
    },
    {
        "topic": "Parking & Location Access",
        "domain": "General",
        "keywords": [
            "parking", "park", "traffic", "lift", "elevator", "wheelchair",
            "entrance", "access", "accessible", "distance", "branch", "location",
            "பார்க்கிங்", "லிப்ட்",
        ],
        "actions": [
            "Add clear parking signage, nearby overflow directions, or valet/drop-off assistance during peak hours.",
            "Ensure elevator and wheelchair accessibility information is displayed clearly at booking time.",
        ],
    },
    # --- Hospitality / Retail / Delivery ---
    {
        "topic": "Food & Order Quality",
        "domain": "Hospitality",
        "keywords": [
            "food", "taste", "tasty", "meal", "canteen", "cafeteria", "fresh",
            "spicy", "cold", "hot", "dish", "menu", "portion", "restaurant",
            "உணவு", "சுவை",
        ],
        "actions": [
            "Audit kitchen temperature checks and portion consistency during rush hours.",
            "Rotate menu feedback surveys to quickly fix underperforming dishes.",
        ],
    },
    {
        "topic": "Delivery & Packaging",
        "domain": "Retail",
        "keywords": [
            "delivery", "shipping", "shipped", "package", "packaging", "courier",
            "tracking", "order", "orders", "arrived", "sku", "damaged", "missing",
            "replacement", "return", "returns",
        ],
        "actions": [
            "Send proactive courier tracking updates and verify items before dispatch.",
            "Fast-track replacements for damaged or wrong items without repeating manual tickets.",
        ],
    },
    # --- Software / SaaS ---
    {
        "topic": "App, Dashboard & UX",
        "domain": "Software",
        "keywords": [
            "app", "website", "portal", "dashboard", "ui", "ux", "interface",
            "login", "bug", "bugs", "crash", "crashes", "freeze", "froze", "error",
            "export", "upload", "mobile", "screen", "navigation", "feature",
            "features", "analytics", "software", "platform", "tool", "timeout",
        ],
        "actions": [
            "Prioritize mobile layout fixes, export stability, and clear inline error messages.",
            "Monitor load times and session timeouts during peak usage windows.",
        ],
    },
]

# Domain detection signals for a helpful business-type badge
DOMAIN_SIGNALS: Dict[str, set[str]] = {
    "Healthcare / Hospital": {
        "doctor", "doctors", "nurse", "nursing", "hospital", "clinic", "patient",
        "patients", "ward", "pharmacy", "medicine", "scan", "mri", "blood",
        "appointment", "discharge", "treatment", "checkup", "maruthuvar", "டாக்டர்", "மருத்துவமனை",
    },
    "Education / Training Institute": {
        "trainer", "trainers", "faculty", "course", "courses", "syllabus", "batch",
        "batches", "placement", "placements", "student", "students", "class", "classes",
        "mentor", "curriculum", "internship", "certificate", "classroom", "ஆசிரியர்", "பயிற்சி",
    },
    "Hospitality / Restaurant": {
        "food", "taste", "meal", "menu", "restaurant", "hotel", "room", "chef",
        "canteen", "dinner", "lunch", "breakfast", "waiter", "உணவு",
    },
    "Retail / E-commerce": {
        "delivery", "shipping", "package", "packaging", "order", "orders", "courier",
        "sku", "refund", "product", "tracking", "replacement", "store",
    },
    "SaaS / Software": {
        "dashboard", "analytics", "software", "platform", "subscription", "export",
        "csv", "excel", "onboarding", "ticket", "webhook", "api", "browser", "login",
    },
}


def _tokenize_multilingual(text: str) -> List[str]:
    """Extract meaningful English, Thanglish, and Tamil tokens excluding stopwords."""
    raw = re.findall(r"[\u0B80-\u0BFF]+|[a-zA-Z]{3,}", (text or "").lower())
    return [tok for tok in raw if tok not in STOPWORDS and len(tok) >= 3]


def _matches_keyword(text_lower: str, keyword: str) -> bool:
    """Word-boundary match for Latin keywords; substring match for Tamil Unicode words."""
    if re.search(r"[\u0B80-\u0BFF]", keyword):
        return keyword in text_lower
    pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
    return bool(re.search(pattern, text_lower))


def detect_business_domain(reviews: List[Dict[str, Any]]) -> str:
    """Infer the likely business type from the vocabulary inside the uploaded reviews."""
    counts: Counter = Counter()
    for rev in reviews:
        text_low = rev["review_text"].lower()
        cat_low = str(rev.get("category", "")).lower()
        combined = f"{text_low} {cat_low}"
        tokens = set(re.findall(r"[\u0B80-\u0BFF]+|[a-zA-Z]{2,}", combined))
        for domain, vocab in DOMAIN_SIGNALS.items():
            hits = len(tokens & vocab)
            if hits:
                counts[domain] += hits
    if not counts:
        return "General Business"
    best_domain, best_score = counts.most_common(1)[0]
    if best_score < 2:
        return "General Business"
    return best_domain


def _extract_keywords_and_bigrams(
    reviews: List[Dict[str, Any]],
    limit: int = 12,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Count top unique-per-review unigrams and bigrams across a subset of reviews."""
    unigram_counts: Counter = Counter()
    bigram_counts: Counter = Counter()

    for rev in reviews:
        tokens = _tokenize_multilingual(rev["review_text"])
        unigram_counts.update(set(tokens))
        bigrams = {
            f"{tokens[i]} {tokens[i + 1]}"
            for i in range(len(tokens) - 1)
            if tokens[i] != tokens[i + 1]
        }
        bigram_counts.update(bigrams)

    top_keywords = [{"word": w, "count": c} for w, c in unigram_counts.most_common(limit)]
    top_bigrams = [{"phrase": p, "count": c} for p, c in bigram_counts.most_common(limit) if c >= 2]
    if not top_bigrams and bigram_counts:
        top_bigrams = [{"phrase": p, "count": c} for p, c in bigram_counts.most_common(min(6, limit))]
    return top_keywords, top_bigrams


def _discover_dynamic_topics(
    reviews: List[Dict[str, Any]],
    matched_concept_keywords: set[str],
    existing_topic_names: set[str],
    max_custom: int = 6,
) -> List[Dict[str, Any]]:
    """
    Mine brand-new dataset-specific topics directly from the reviews that aren't
    already covered by our cross-industry concept clusters.
    Ensures the system adapts cleanly to ANY business domain or unseen dataset!
    """
    min_doc_freq = 2 if len(reviews) >= 6 else 1

    # 1. Include genuine category/department column values if present and varied
    cat_counts: Counter = Counter()
    for rev in reviews:
        cat = str(rev.get("category") or "").strip()
        if cat and cat.lower() not in {"general", "other", "n/a", "none", "nan"}:
            cat_counts[cat] += 1

    custom_topics: List[Dict[str, Any]] = []
    used_labels = {name.lower() for name in existing_topic_names}

    # Add uncovered uploaded categories when meaningful
    for cat_name, cnt in cat_counts.most_common(5):
        if cnt < min_doc_freq:
            continue
        low = cat_name.lower()
        # Skip if essentially identical to an already matched concept label
        if low in used_labels or any(low in u or u in low for u in used_labels):
            continue
        # Only add categories that don't just repeat a single covered word
        cat_tokens = set(_tokenize_multilingual(cat_name))
        if cat_tokens and cat_tokens.issubset(matched_concept_keywords):
            continue
        custom_topics.append({
            "topic": cat_name,
            "source": "category_column",
            "keywords": [cat_name.lower()],
            "actions": [
                f"Review feedback tagged under '{cat_name}' with the team responsible to resolve recurring friction.",
                f"Track monthly sentiment specifically for '{cat_name}' after implementing targeted improvements.",
            ],
        })
        used_labels.add(low)

    # 2. Mine frequent uncovered bigrams & unigrams directly from review text
    term_df: Counter = Counter()
    bigram_df: Counter = Counter()

    for rev in reviews:
        tokens = _tokenize_multilingual(rev["review_text"])
        uncovered = [t for t in tokens if t not in matched_concept_keywords]
        term_df.update(set(uncovered))

        for i in range(len(tokens) - 1):
            a, b = tokens[i], tokens[i + 1]
            if a == b:
                continue
            if a in matched_concept_keywords and b in matched_concept_keywords:
                continue
            bigram_df[f"{a} {b}"] += 1

    # Prefer strong descriptive bigrams first (e.g. "mock interview", "hostel food")
    for phrase, cnt in bigram_df.most_common(12):
        if len(custom_topics) >= max_custom:
            break
        if cnt < max(min_doc_freq, 2):
            break
        label = phrase.title()
        if label.lower() in used_labels:
            continue
        # Verify phrase actually appears in distinct reviews
        actual_hits = sum(1 for r in reviews if phrase in r["review_text"].lower())
        if actual_hits < max(min_doc_freq, 2):
            continue
        custom_topics.append({
            "topic": label,
            "source": "discovered_phrase",
            "keywords": [phrase],
            "actions": [
                f"Investigate the recurring mentions of '{phrase}' directly with affected customers and front-line staff.",
                f"Set a measurable improvement target for '{phrase}' and verify progress in the next upload.",
            ],
        })
        used_labels.add(label.lower())
        for tok in phrase.split():
            matched_concept_keywords.add(tok)

    # Then strong uncovered unigrams
    generic_skip = {
        "still", "even", "much", "many", "first", "last", "next", "make", "made",
        "came", "went", "gave", "took", "back", "home", "life", "work", "real",
        "full", "free", "high", "low", "long", "short", "part", "help", "sure",
        "able", "left", "right", "done", "seen", "said", "know", "look", "year",
        "staffs", "team", "members", "people", "person", "guys", "everyone",
        "loved", "love", "liked", "hated", "hate", "enjoyed", "expected",
        "received", "ordered", "bought", "paid", "tried", "found", "booked",
        "friendly", "polite", "helpful", "quick", "fast", "clean", "dirty",
        "fresh", "stale", "burnt", "melted", "early", "late", "slow", "rude",
        "disappointing", "satisfied", "unsatisfied", "honest", "worth", "overall",
    }
    for word, cnt in term_df.most_common(15):
        if len(custom_topics) >= max_custom:
            break
        if cnt < max(min_doc_freq, 3 if len(reviews) >= 25 else min_doc_freq):
            break
        if word in generic_skip or word in matched_concept_keywords:
            continue
        label = word.title()
        if label.lower() in used_labels:
            continue
        custom_topics.append({
            "topic": label,
            "source": "discovered_keyword",
            "keywords": [word],
            "actions": [
                f"Audit customer feedback mentioning '{word}' to uncover the root cause and owner.",
                f"Share top verbatim quotes about '{word}' in your weekly team review and define one quick win.",
            ],
        })
        used_labels.add(label.lower())

    return custom_topics


def _review_has_complaint_for_topic(review: Dict[str, Any], keywords: List[str], category_match: bool = False) -> bool:
    """
    Determine whether a review expresses a COMPLAINT about a specific topic.
    Checks Negative reviews matching the topic AND Mixed reviews whose extracted
    complaint clauses match the topic (so dual-intent praise+complaint reviews
    count accurately toward complaints!).
    """
    sent = review.get("sentiment", "Neutral")
    if sent == "Negative":
        if category_match:
            return True
        low = review["review_text"].lower()
        return any(_matches_keyword(low, kw) for kw in keywords)
    if sent == "Mixed":
        complaint_text = " ".join(review.get("complaint_points") or []).lower()
        if complaint_text and any(_matches_keyword(complaint_text, kw) for kw in keywords):
            return True
        # If mixed review has category matching this topic and negative clause exists
        if category_match and review.get("complaint_points"):
            return True
    return False


def _review_has_praise_for_topic(review: Dict[str, Any], keywords: List[str], category_match: bool = False) -> bool:
    """Check whether a review expresses PRAISE about a specific topic."""
    sent = review.get("sentiment", "Neutral")
    if sent == "Positive":
        if category_match:
            return True
        low = review["review_text"].lower()
        return any(_matches_keyword(low, kw) for kw in keywords)
    if sent == "Mixed":
        praise_text = " ".join(review.get("praise_points") or []).lower()
        if praise_text and any(_matches_keyword(praise_text, kw) for kw in keywords):
            return True
        if category_match and review.get("praise_points"):
            return True
    return False


def build_monthly_breakdown(reviews: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate sentiment metrics grouped by YYYY-MM month key."""
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rev in reviews:
        mk = (rev.get("month_key") or "").strip()
        if mk:
            buckets[mk].append(rev)

    rows: List[Dict[str, Any]] = []
    for mk in sorted(buckets.keys()):
        items = buckets[mk]
        total = len(items)
        pos = sum(1 for r in items if r["sentiment"] == "Positive")
        neg = sum(1 for r in items if r["sentiment"] == "Negative")
        neu = sum(1 for r in items if r["sentiment"] == "Neutral")
        mix = sum(1 for r in items if r["sentiment"] == "Mixed")
        flagged = sum(1 for r in items if r.get("needs_review"))
        avg_comp = round(sum(float(r["compound"]) for r in items) / total, 4)

        # Find top complaint topic in this month
        topic_neg_counts: Counter = Counter()
        for r in items:
            if r["sentiment"] in ("Negative", "Mixed"):
                for t in r.get("topics") or []:
                    if t != "General Feedback":
                        topic_neg_counts[t] += 1
        top_complaint = topic_neg_counts.most_common(1)[0][0] if topic_neg_counts else "None"

        rows.append({
            "month": mk,
            "total_reviews": total,
            "positive_count": pos,
            "negative_count": neg,
            "neutral_count": neu,
            "mixed_count": mix,
            "flagged_count": flagged,
            "positive_pct": round((pos / total) * 100, 1),
            "negative_pct": round((neg / total) * 100, 1),
            "neutral_pct": round((neu / total) * 100, 1),
            "mixed_pct": round((mix / total) * 100, 1),
            "average_compound": avg_comp,
            "top_complaint": top_complaint,
        })
    return rows


def extract_customer_insights(reviews: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Derive dynamically discovered topics, ranked recurring complaints (with actual
    review counts & verbatim supporting text), appreciated services, keywords,
    domain label, monthly trends, and evidence-backed recommendations.

    Also populates `rev['topics']` on each review dict in place!
    """
    if not reviews:
        return {
            "detected_domain": "General Business",
            "discovered_topics": [],
            "common_complaints": [],
            "appreciated_services": [],
            "positive_keywords": [],
            "negative_keywords": [],
            "positive_phrases": [],
            "negative_phrases": [],
            "improvement_areas": [],
            "theme_breakdown": [],
            "monthly_breakdown": [],
            "recommendations": [],
        }

    detected_domain = detect_business_domain(reviews)

    positive_reviews = [r for r in reviews if r["sentiment"] in ("Positive", "Mixed")]
    negative_reviews = [r for r in reviews if r["sentiment"] in ("Negative", "Mixed")]

    pos_keywords, pos_phrases = _extract_keywords_and_bigrams(
        [r for r in reviews if r["sentiment"] == "Positive" or r.get("praise_points")],
        limit=12,
    )
    neg_keywords, neg_phrases = _extract_keywords_and_bigrams(
        [r for r in reviews if r["sentiment"] == "Negative" or r.get("complaint_points")],
        limit=12,
    )

    # Phase 1: Match broad cross-industry concepts that actually appear in this dataset
    active_rules: List[Dict[str, Any]] = []
    matched_concept_keywords: set[str] = set()
    existing_names: set[str] = set()

    for rule in CROSS_INDUSTRY_CONCEPTS:
        hits = 0
        for rev in reviews:
            low = rev["review_text"].lower()
            if any(_matches_keyword(low, kw) for kw in rule["keywords"]):
                hits += 1
                for kw in rule["keywords"]:
                    if _matches_keyword(low, kw):
                        matched_concept_keywords.add(kw)
        if hits > 0:
            active_rules.append({
                "topic": rule["topic"],
                "source": "concept_cluster",
                "keywords": rule["keywords"],
                "actions": rule["actions"],
            })
            existing_names.add(rule["topic"])

    # Phase 2: Dynamically discover dataset-specific topics NOT covered by clusters
    custom_rules = _discover_dynamic_topics(
        reviews=reviews,
        matched_concept_keywords=matched_concept_keywords,
        existing_topic_names=existing_names,
        max_custom=6,
    )
    all_rules = active_rules + custom_rules

    # Reset and assign topics on every review
    for rev in reviews:
        rev["topics"] = []

    theme_breakdown: List[Dict[str, Any]] = []
    complaints: List[Dict[str, Any]] = []
    appreciated_services: List[Dict[str, Any]] = []
    improvement_areas: List[Dict[str, Any]] = []

    for rule in all_rules:
        topic_name = rule["topic"]
        kws = rule["keywords"]
        is_cat_topic = rule["source"] == "category_column"

        matched_all: List[Dict[str, Any]] = []
        matched_pos: List[Dict[str, Any]] = []
        matched_neg: List[Dict[str, Any]] = []
        matched_neu: List[Dict[str, Any]] = []

        for rev in reviews:
            low = rev["review_text"].lower()
            cat_match = is_cat_topic and str(rev.get("category") or "").strip().lower() == topic_name.lower()
            kw_match = any(_matches_keyword(low, kw) for kw in kws)
            if not (cat_match or kw_match):
                continue

            matched_all.append(rev)
            if topic_name not in rev["topics"]:
                rev["topics"].append(topic_name)

            is_comp = _review_has_complaint_for_topic(rev, kws, category_match=cat_match)
            is_pr = _review_has_praise_for_topic(rev, kws, category_match=cat_match)

            if is_comp:
                matched_neg.append(rev)
            if is_pr:
                matched_pos.append(rev)
            if not is_comp and not is_pr:
                matched_neu.append(rev)

        total_mentions = len(matched_all)
        if total_mentions == 0:
            continue

        pos_count = len(matched_pos)
        neg_count = len(matched_neg)
        neu_count = len(matched_neu)
        neg_rate = round((neg_count / total_mentions) * 100, 1)
        pos_rate = round((pos_count / total_mentions) * 100, 1)

        theme_breakdown.append({
            "theme": topic_name,
            "source": rule["source"],
            "total_mentions": total_mentions,
            "positive_mentions": pos_count,
            "negative_mentions": neg_count,
            "neutral_mentions": neu_count,
            "negative_rate": neg_rate,
            "positive_rate": pos_rate,
        })

        # Evidence keywords actually observed in reviews
        obs_counts: Counter = Counter()
        for rev in matched_neg:
            low = rev["review_text"].lower()
            for kw in kws:
                if _matches_keyword(low, kw):
                    obs_counts[kw] += 1
        neg_evidence_terms = [k for k, _ in obs_counts.most_common(5)]

        if neg_count > 0:
            sorted_neg = sorted(matched_neg, key=lambda r: r["compound"])
            share_of_neg = round((neg_count / len(negative_reviews)) * 100, 1) if negative_reviews else 0.0
            samples = []
            for r in sorted_neg[:3]:
                # Show the specific complaint clause when available alongside full text
                excerpt = (r.get("complaint_points") or [r["review_text"]])[0]
                samples.append({
                    "row_number": r["row_number"],
                    "text": r["review_text"],
                    "excerpt": excerpt,
                    "compound": r["compound"],
                    "language": r.get("language", "English"),
                    "date": r.get("date_iso") or r.get("date", ""),
                    "sentiment": r["sentiment"],
                })

            complaints.append({
                "theme": topic_name,
                "source": rule["source"],
                "summary": (
                    f"{neg_count} review{'s' if neg_count != 1 else ''} raise complaints about {topic_name}"
                    + (f" ({', '.join(neg_evidence_terms[:3])})" if neg_evidence_terms else "")
                ),
                "count": neg_count,
                "total_topic_mentions": total_mentions,
                "topic_negative_rate": neg_rate,
                "share_of_negative_pct": share_of_neg,
                "keywords": neg_evidence_terms,
                "sample_reviews": samples,
                "_actions": rule["actions"],
                "_neg_rate": neg_rate,
            })

            improvement_areas.append({
                "area": topic_name,
                "focus": f"Terms observed: {', '.join(neg_evidence_terms[:4])}" if neg_evidence_terms else f"Customer concerns in {topic_name}",
                "negative_mentions": neg_count,
                "total_mentions": total_mentions,
                "negative_rate": neg_rate,
                "severity": "High" if (neg_count >= 5 or (neg_count >= 2 and neg_rate >= 50.0)) else ("Medium" if neg_count >= 2 else "Low"),
            })

        if pos_count > 0:
            sorted_pos = sorted(matched_pos, key=lambda r: r["compound"], reverse=True)
            pos_obs: Counter = Counter()
            for rev in matched_pos:
                low = rev["review_text"].lower()
                for kw in kws:
                    if _matches_keyword(low, kw):
                        pos_obs[kw] += 1
            pos_terms = [k for k, _ in pos_obs.most_common(5)]

            appreciated_services.append({
                "theme": topic_name,
                "source": rule["source"],
                "summary": (
                    f"{pos_count} review{'s' if pos_count != 1 else ''} praise {topic_name}"
                    + (f" ({', '.join(pos_terms[:3])})" if pos_terms else "")
                ),
                "count": pos_count,
                "share_of_positive_pct": round((pos_count / len(positive_reviews)) * 100, 1) if positive_reviews else 0.0,
                "keywords": pos_terms,
                "sample_reviews": [
                    {
                        "row_number": r["row_number"],
                        "text": r["review_text"],
                        "excerpt": (r.get("praise_points") or [r["review_text"]])[0],
                        "compound": r["compound"],
                        "language": r.get("language", "English"),
                        "date": r.get("date_iso") or r.get("date", ""),
                    }
                    for r in sorted_pos[:2]
                ],
            })

    # Assign 'General Feedback' only to reviews that didn't match any discovered topic
    for rev in reviews:
        if not rev["topics"]:
            rev["topics"] = ["General Feedback"]

    # Fallback complaint bucket if there are negative/mixed reviews without matched topics
    if negative_reviews and not complaints:
        sorted_neg = sorted(negative_reviews, key=lambda r: r["compound"])
        top_terms = [kw["word"] for kw in neg_keywords[:5]]
        complaints.append({
            "theme": "General Customer Pain Points",
            "source": "fallback",
            "summary": "Negative sentiment detected in customer reviews without a single repeated topic cluster.",
            "count": len(negative_reviews),
            "total_topic_mentions": len(reviews),
            "topic_negative_rate": round((len(negative_reviews) / len(reviews)) * 100, 1),
            "share_of_negative_pct": 100.0,
            "keywords": top_terms,
            "sample_reviews": [
                {
                    "row_number": r["row_number"],
                    "text": r["review_text"],
                    "excerpt": (r.get("complaint_points") or [r["review_text"]])[0],
                    "compound": r["compound"],
                    "language": r.get("language", "English"),
                    "date": r.get("date_iso") or r.get("date", ""),
                    "sentiment": r["sentiment"],
                }
                for r in sorted_neg[:3]
            ],
            "_actions": [
                "Review flagged negative comments directly and tag root causes with your team.",
                "Follow up with affected customers using the reply drafting workflow.",
            ],
            "_neg_rate": round((len(negative_reviews) / len(reviews)) * 100, 1),
        })

    # Sort complaints strictly by ACTUAL review count (descending), then rate
    complaints.sort(key=lambda x: (x["count"], x["topic_negative_rate"]), reverse=True)
    for rank, item in enumerate(complaints, start=1):
        item["rank"] = rank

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
        detected_domain=detected_domain,
    )

    clean_complaints = [
        {k: v for k, v in item.items() if not k.startswith("_")}
        for item in complaints
    ]

    discovered_topics = sorted({
        t for r in reviews for t in (r.get("topics") or [])
    })

    monthly_breakdown = build_monthly_breakdown(reviews)

    return {
        "detected_domain": detected_domain,
        "discovered_topics": discovered_topics,
        "common_complaints": clean_complaints,
        "appreciated_services": appreciated_services,
        "positive_keywords": pos_keywords,
        "negative_keywords": neg_keywords,
        "positive_phrases": pos_phrases,
        "negative_phrases": neg_phrases,
        "improvement_areas": improvement_areas,
        "theme_breakdown": theme_breakdown,
        "monthly_breakdown": monthly_breakdown,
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
    detected_domain: str,
) -> List[Dict[str, Any]]:
    """Build actionable, domain-aware recommendations strictly grounded in review evidence."""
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
                f"0 complaint reviews found out of {len(reviews)} analyzed ({detected_domain}). "
                f"Frequent positive keywords: {top_pos}."
            ),
            "sample_quote": (
                appreciated_services[0]["sample_reviews"][0]["text"]
                if appreciated_services and appreciated_services[0]["sample_reviews"]
                else ""
            ),
            "action_steps": [
                "Feature verified positive customer feedback in outreach and onboarding materials.",
                "Monitor neutral or flagged reviews to proactively uncover silent friction points.",
            ],
        })
        return recommendations

    for idx, comp in enumerate(complaints[:6], start=1):
        count = comp["count"]
        share = comp["share_of_negative_pct"]
        neg_rate = comp.get("_neg_rate", 0.0)
        kw_list = ", ".join(comp["keywords"]) if comp["keywords"] else (
            ", ".join(k["word"] for k in neg_keywords[:4])
        )
        priority = "High" if (count >= 4 or (count >= 2 and (share >= 20.0 or neg_rate >= 45.0))) else "Medium"

        sample_quote = (
            comp["sample_reviews"][0]["text"]
            if comp["sample_reviews"]
            else ""
        )

        recommendations.append({
            "id": f"REC-{idx}",
            "priority": priority,
            "theme": comp["theme"],
            "title": f"Rank #{comp.get('rank', idx)} Priority: Improve {comp['theme']}",
            "evidence": (
                f"Detected in {count} actual review{'s' if count != 1 else ''} "
                f"({share}% of reviews with complaints; {neg_rate}% complaint rate within this topic). "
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
            "title": f"Sustain Strength in {best['theme']}",
            "evidence": (
                f"Praised in {best['count']} review{'s' if best['count'] != 1 else ''} "
                f"({best['share_of_positive_pct']}% of reviews with praise). "
                f"Observed terms: {kw_str}."
            ),
            "sample_quote": (
                best["sample_reviews"][0]["text"]
                if best["sample_reviews"]
                else ""
            ),
            "action_steps": [
                f"Recognize the team behind {best['theme']} and document what customers consistently praise.",
                "Highlight these real strengths in brochures, websites, and customer follow-ups.",
            ],
        })

    flagged_count = sum(1 for r in reviews if r.get("needs_review"))
    if flagged_count > 0:
        recommendations.append({
            "id": f"REC-{len(recommendations) + 1}",
            "priority": "Medium",
            "theme": "Quality Check & Flagged Reviews",
            "title": f"Manually Verify {flagged_count} Hard-to-Interpret Review{'s' if flagged_count != 1 else ''}",
            "evidence": (
                f"{flagged_count} review{'s' if flagged_count != 1 else ''} flagged for sarcasm, very short/vague text, "
                "symbols-only content, or rating-vs-text mismatch."
            ),
            "sample_quote": next((r["review_text"] for r in reviews if r.get("needs_review")), ""),
            "action_steps": [
                "Open the Review Analysis tab and click the 'Flagged' filter to inspect each ambiguous entry.",
                "Draft polite follow-up replies asking unclear reviewers for concrete details.",
            ],
        })

    return recommendations
