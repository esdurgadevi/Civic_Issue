# api/utils.py
# These replace calculateDistance, detectSpamContent, checkForDuplicateIssues etc.

import math
import json
import subprocess
import sys
import os
import re


# ─── DISTANCE (Haversine) ─────────────────────────────────────────────────────

def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371000  # meters
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (math.sin(d_lat/2)**2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(d_lon/2)**2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


# ─── TEXT SIMILARITY ──────────────────────────────────────────────────────────

def calculate_text_similarity(text1, text2):
    # Jaccard similarity
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())
    intersection = words1 & words2
    union = words1 | words2
    jaccard = len(intersection) / len(union) if union else 0

    # Levenshtein similarity
    s1, s2 = text1.lower(), text2.lower()
    rows, cols = len(s2) + 1, len(s1) + 1
    matrix = [[0]*cols for _ in range(rows)]
    for i in range(rows): matrix[i][0] = i
    for j in range(cols): matrix[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if s2[i-1] == s1[j-1] else 1
            matrix[i][j] = min(
                matrix[i-1][j] + 1,
                matrix[i][j-1] + 1,
                matrix[i-1][j-1] + cost
            )
    max_len = max(len(s1), len(s2))
    lev = 1 - (matrix[-1][-1] / max_len) if max_len > 0 else 1

    return (jaccard * 0.6) + (lev * 0.4)


# ─── KEYWORD EXTRACTION ───────────────────────────────────────────────────────

def extract_keywords(text, title='', category=''):
    stop_words = {
        'the','a','an','and','or','but','in','on','at','to','for',
        'of','with','by','is','are','was','were','be','been','being',
        'have','has','had','do','does','did','will','would','could',
        'should','may','might','must','can','this','that','these','those'
    }
    combined = f"{title} {category} {text}".lower()
    words = re.findall(r'\b\w{3,}\b', combined)
    freq = {}
    for w in words:
        if w not in stop_words:
            freq[w] = freq.get(w, 0) + 1
    sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return [w for w, _ in sorted_words[:10]]


# ─── SPAM DETECTION ───────────────────────────────────────────────────────────

def detect_spam_content(title, description, category):
    spam_score = 0
    text = f"{title} {description}".lower()

    spam_phrases = [
        'click here', 'free money', 'urgent action required',
        'act now', 'limited time', 'congratulations',
        'you have won', 'claim now'
    ]

    if re.search(r'(.+?)\1{2,}', text): spam_score += 30
    if re.search(r'[A-Z]{5,}', title + description): spam_score += 20
    for phrase in spam_phrases:
        if phrase in text: spam_score += 25
    unusual_chars = re.findall(r'[^\w\s\.,!?-]', title + description)
    if len(unusual_chars) > 5: spam_score += 15
    if len(title) < 5 or len(description) < 10: spam_score += 20

    category_keywords = {
        'Roads': ['road','street','pothole','traffic','pavement','asphalt'],
        'Electricity': ['power','electricity','light','electric','outage','wire'],
        'Water Supply': ['water','pipe','leak','supply','tap','drainage'],
        'Sanitation': ['garbage','waste','clean','dump','toilet','sewage'],
        'Public Safety': ['safety','crime','danger','security','emergency','accident']
    }

    if category in category_keywords:
        has_relevant = any(kw in text for kw in category_keywords[category])
        if not has_relevant: spam_score += 15

    return {
        'isSpam': spam_score > 50,
        'spamScore': spam_score,
        'confidence': min(spam_score / 100, 1)
    }


# ─── SEVERITY PREDICTION ─────────────────────────────────────────────────────

def predict_issue_severity(title, description, category, lat, lng):
    try:
        script_path = os.path.join(os.path.dirname(__file__), '..', 'predict_severity.py')
        data = json.dumps({
            'title': title, 'description': description,
            'category': category, 'lat': lat, 'lng': lng, 'upvotes': 0
        })
        result = subprocess.run(
            [sys.executable, script_path, data],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return json.loads(result.stdout)
    except Exception as e:
        print(f"Python model error: {e}")

    # Fallback to rule-based
    return rule_based_severity(title, description, category)


def rule_based_severity(title, description, category):
    text = f"{title} {description}".lower()

    critical_patterns = {
        'Electricity': [r'electric.*water|live.*wire', r'transformer.*fire'],
        'Roads': [r'bridge.*collapse|sinkhole', r'landslide'],
        'Water Supply': [r'water.*contamination', r'sewage.*leak|pipe.*burst'],
        'Public Safety': [r'active.*shooter|building.*fire', r'explosion'],
        'Sanitation': [r'hazardous.*waste|chemical.*spill', r'biohazard']
    }

    cross_patterns = [
        r'immediate.*danger|life.*threatening',
        r'emergency.*services', r'children.*at.*risk', r'evacuation.*needed'
    ]

    if category in critical_patterns:
        for pattern in critical_patterns[category]:
            if re.search(pattern, text):
                return {'severity': 3, 'is_critical': True, 'reason': f'Critical pattern in {category}'}

    for pattern in cross_patterns:
        if re.search(pattern, text):
            return {'severity': 3, 'is_critical': True, 'reason': 'Critical pattern detected'}

    return {'severity': 1, 'is_critical': False, 'reason': 'Default classification'}


# ─── DUPLICATE CHECK ──────────────────────────────────────────────────────────

def check_for_duplicates(title, category, lat, lng, description):
    from .models import Issue  # import here to avoid circular import

    PROXIMITY = 20       # meters
    TITLE_THRESH = 0.7
    KEYWORD_THRESH = 0.5
    OVERALL_THRESH = 0.65

    nearby = Issue.objects.filter(
        category=category,
        lat__range=(lat - 0.01, lat + 0.01),
        lng__range=(lng - 0.01, lng + 0.01)
    ).exclude(status__in=['Resolved', 'Spam', 'Removed'])

    new_keywords = extract_keywords(description, title, category)

    for issue in nearby:
        distance = calculate_distance(lat, lng, issue.lat, issue.lng)
        if distance <= PROXIMITY:
            title_sim   = calculate_text_similarity(title, issue.title)
            desc_sim    = calculate_text_similarity(description, issue.description)
            existing_kw = json.loads(issue.keywords or '[]')
            overlap     = len([k for k in new_keywords if k in existing_kw])
            kw_overlap  = overlap / max(len(new_keywords), len(existing_kw), 1)
            overall_sim = (title_sim * 0.4) + (desc_sim * 0.4) + (kw_overlap * 0.2)

            if title_sim >= TITLE_THRESH or overall_sim >= OVERALL_THRESH or kw_overlap >= KEYWORD_THRESH:
                return {
                    'isDuplicate': True,
                    'existingIssue': {'id': issue.id, 'title': issue.title, 'status': issue.status},
                    'distance': round(distance),
                    'titleSimilarity': round(title_sim * 100),
                    'overallSimilarity': round(overall_sim * 100)
                }

    return {'isDuplicate': False}