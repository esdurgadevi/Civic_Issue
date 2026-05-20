import os
import re
import joblib
import numpy as np
from datetime import datetime
from django.conf import settings

# Load models at startup to keep them in memory
MODEL_DIR = os.path.dirname(__file__)
try:
    model_path = os.path.join(MODEL_DIR, 'severity_model.pkl')
    tfidf_path = os.path.join(MODEL_DIR, 'tfidf_vectorizer.pkl')
    model = joblib.load(model_path)
    tfidf = joblib.load(tfidf_path)
    model_available = True
except Exception as e:
    model = None
    tfidf = None
    model_available = False
    print(f"Warning: ML Models not loaded: {e}")

# Critical issue patterns for Rule-based fallback
criticalIssuePatterns = {
    "Electricity": [
        re.compile(r'electric.*water|water.*electric|live.*wire.*water|wire.*water', re.IGNORECASE),
        re.compile(r'transformer.*fire|substation.*explosion', re.IGNORECASE),
        re.compile(r'power line.*down|wire.*down.*road', re.IGNORECASE),
        re.compile(r'electric shock|electrocution', re.IGNORECASE)
    ],
    "Roads": [
        re.compile(r'bridge.*collapse|bridge.*damage|overpass.*damage', re.IGNORECASE),
        re.compile(r'road.*collapse|sinkhole|major.*pothole', re.IGNORECASE),
        re.compile(r'landslide|rockslide', re.IGNORECASE),
        re.compile(r'major.*accident|fatal.*accident', re.IGNORECASE)
    ],
    "Water Supply": [
        re.compile(r'water.*contamination|contaminated.*water', re.IGNORECASE),
        re.compile(r'sewage.*leak|sewage.*water', re.IGNORECASE),
        re.compile(r'main.*break|pipe.*burst', re.IGNORECASE),
        re.compile(r'no.*water.*hospital|hospital.*no.*water', re.IGNORECASE)
    ],
    "Public Safety": [
        re.compile(r'active.*shooter|gun.*violence', re.IGNORECASE),
        re.compile(r'fire.*building|building.*fire', re.IGNORECASE),
        re.compile(r'explosion|blast', re.IGNORECASE),
        re.compile(r'violent.*crime|assault|robbery', re.IGNORECASE),
        re.compile(r'chemical.*leak|gas.*leak', re.IGNORECASE)
    ],
    "Sanitation": [
        re.compile(r'hazardous.*waste|toxic.*waste', re.IGNORECASE),
        re.compile(r'chemical.*spill|gas.*leak', re.IGNORECASE),
        re.compile(r'medical.*waste|biohazard', re.IGNORECASE),
        re.compile(r'garbage.*hospital|hospital.*waste', re.IGNORECASE)
    ]
}

crossCategoryCriticalPatterns = [
    re.compile(r'immediate.*danger|life.*threatening', re.IGNORECASE),
    re.compile(r'emergency.*services|ambulance.*needed', re.IGNORECASE),
    re.compile(r'children.*at.*risk|school.*safety', re.IGNORECASE),
    re.compile(r'hospital.*affected|medical.*facility', re.IGNORECASE),
    re.compile(r'evacuation.*needed|evacuate', re.IGNORECASE)
]

def ruleBasedSeverityPrediction(title, description, category):
    text = f"{title} {description}".lower()
    
    if category in criticalIssuePatterns:
        for pattern in criticalIssuePatterns[category]:
            if pattern.search(text):
                return {'severity': 3, 'is_critical': True, 'reason': f"Critical pattern detected in {category}"}
    
    for pattern in crossCategoryCriticalPatterns:
        if pattern.search(text):
            return {'severity': 3, 'is_critical': True, 'reason': "Critical pattern detected"}
    
    return {'severity': 1, 'is_critical': False, 'reason': "No critical patterns"}

def predict_severity(title, description, category, lat, lng, upvotes=0):
    rule_result = ruleBasedSeverityPrediction(title, description, category)
    if rule_result['is_critical']:
        return rule_result
    
    if model_available and model is not None and tfidf is not None:
        try:
            combined_text = f"{title} {description}"
            category_mapping = {'Roads': 0, 'Electricity': 1, 'Water Supply': 2, 'Sanitation': 3, 'Public Safety': 4, 'Other': 5}
            category_encoded = category_mapping.get(category, 5)
            
            now = datetime.now()
            hour = now.hour
            day_of_week = now.weekday()
            is_weekend = 1 if day_of_week >= 5 else 0
            
            city_center = (12.8585, 80.1800)
            distance_to_center = np.sqrt((lat - city_center[0])**2 + (lng - city_center[1])**2) if lat and lng else 0
            
            title_length = len(title)
            description_length = len(description)
            
            urgency_keywords = ['urgent', 'emergency', 'immediate', 'critical', 'danger', 'life-threatening']
            urgency_score = sum(1 for word in urgency_keywords if word in combined_text.lower())
            
            meta_features = np.array([[category_encoded, hour, day_of_week, is_weekend, distance_to_center, title_length, description_length, urgency_score, upvotes]])
            
            text_features = tfidf.transform([combined_text])
            features = np.hstack((text_features.toarray(), meta_features))
            
            severity = int(model.predict(features)[0])
            
            return {'severity': severity, 'is_critical': severity == 3, 'reason': 'Machine learning prediction'}
        except Exception as e:
            print(f"ML prediction error: {e}")
            pass
            
    return rule_result

# Advanced spam detection system
def detectSpamContent(title, description, category):
    spamIndicators = {
        'repetitiveWords': re.compile(r'(.+?)\1{2,}', re.IGNORECASE),
        'excessiveCaps': re.compile(r'[A-Z]{5,}'),
        'spamPhrases': ['click here', 'free money', 'urgent action required', 'act now', 'limited time', 'congratulations', 'you have won', 'claim now'],
        'suspiciousChars': re.compile(r'[^\w\s\.,!?-]'),
        'shortMeaningless': re.compile(r'^.{1,5}$')
    }
    
    spamScore = 0
    text = f"{title} {description}".lower()
    
    if spamIndicators['repetitiveWords'].search(text): spamScore += 30
    if spamIndicators['excessiveCaps'].search(title + description): spamScore += 20
        
    for phrase in spamIndicators['spamPhrases']:
        if phrase in text: spamScore += 25
            
    suspiciousMatches = spamIndicators['suspiciousChars'].findall(title + description)
    if suspiciousMatches and len(suspiciousMatches) > 5: spamScore += 15
        
    if len(title) < 5 or len(description) < 10: spamScore += 20
        
    categoryKeywords = {
        'Roads': ['road', 'street', 'pothole', 'traffic', 'pavement', 'asphalt'],
        'Electricity': ['power', 'electricity', 'light', 'electric', 'outage', 'wire'],
        'Water Supply': ['water', 'pipe', 'leak', 'supply', 'tap', 'drainage'],
        'Sanitation': ['garbage', 'waste', 'clean', 'dump', 'toilet', 'sewage'],
        'Public Safety': ['safety', 'crime', 'danger', 'security', 'emergency', 'accident']
    }
    
    if category in categoryKeywords:
        hasRelevantKeywords = any(keyword in text for keyword in categoryKeywords[category])
        if not hasRelevantKeywords: spamScore += 15
            
    return {'isSpam': spamScore > 50, 'spamScore': spamScore, 'confidence': min(spamScore / 100, 1)}

# Distance checking (Haversine formula)
def calculateDistance(lat1, lon1, lat2, lon2):
    R = 6371
    dLat = (lat2 - lat1) * np.pi / 180
    dLon = (lon2 - lon1) * np.pi / 180
    a = (np.sin(dLat/2) * np.sin(dLat/2) + np.cos(lat1 * np.pi / 180) * np.cos(lat2 * np.pi / 180) * np.sin(dLon/2) * np.sin(dLon/2))
    c = 2 * np.arctan2(np.sqrt(a), np.sqrt(1-a))
    return R * c * 1000

def levenshteinDistance(str1, str2):
    import numpy as np
    size_x = len(str1) + 1
    size_y = len(str2) + 1
    matrix = np.zeros((size_x, size_y))
    for x in range(size_x): matrix [x, 0] = x
    for y in range(size_y): matrix [0, y] = y

    for x in range(1, size_x):
        for y in range(1, size_y):
            if str1[x-1] == str2[y-1]: matrix [x,y] = min(matrix[x-1, y] + 1, matrix[x-1, y-1], matrix[x, y-1] + 1)
            else: matrix [x,y] = min(matrix[x-1,y] + 1, matrix[x-1,y-1] + 1, matrix[x,y-1] + 1)
    return (matrix[size_x - 1, size_y - 1])

def calculateTextSimilarity(text1, text2):
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())
    if not words1 or not words2: return 0
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    jaccardSimilarity = len(intersection) / len(union)
    
    max_len = max(len(text1), len(text2))
    levenshteinSimilarity = 1 - (levenshteinDistance(text1.lower(), text2.lower()) / max_len) if max_len > 0 else 1
    return (jaccardSimilarity * 0.6) + (levenshteinSimilarity * 0.4)

def extractKeywords(text, title='', category=''):
    stopWords = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can', 'this', 'that', 'these', 'those'}
    combinedText = f"{title} {category} {text}".lower()
    words = re.findall(r'\b\w{3,}\b', combinedText)
    keywords = {}
    for word in words:
        if word not in stopWords: keywords[word] = keywords.get(word, 0) + 1
            
    sorted_keywords = sorted(keywords.items(), key=lambda x: x[1], reverse=True)[:10]
    return [k[0] for k in sorted_keywords]
