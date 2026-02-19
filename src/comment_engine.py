"""
Comment generation engine with multiple tone support.
Generates context-aware comments for video transcripts.
"""

import random
import re
from typing import List, Dict

# ─── Tone Templates ──────────────────────────────────────────────────────────

SUPPORTIVE_TEMPLATES = [
    "This is such a great point about {topic}! Really appreciate how you explained it. 🙌",
    "Love the way you broke down {topic}. Super helpful for anyone trying to learn!",
    "Amazing content! The section on {topic} was incredibly insightful. Keep it up! 💯",
    "Wow, I never thought about {topic} that way before. Thank you for sharing this perspective!",
    "This video on {topic} is a gem! Subscribed immediately. Can't wait for more content like this.",
    "Your explanation of {topic} is so clear and easy to follow. Best video I've seen on this!",
    "Huge thanks for covering {topic}! This really helped me understand it better. 🎉",
    "The passion you bring to {topic} is contagious! Really enjoyed watching this.",
    "{topic} can be so confusing, but you made it look easy. Brilliant explanation!",
    "Bookmarking this one! Your take on {topic} is exactly what I needed to hear. 🔥",
]

CRITICAL_TEMPLATES = [
    "Interesting take on {topic}, but I think there are some nuances that were missed here.",
    "While the overview of {topic} is decent, it would benefit from more in-depth analysis.",
    "I'd push back a bit on the {topic} section — there's a counter-argument worth considering.",
    "The discussion of {topic} seems a bit surface-level. Would love to see a deeper dive.",
    "Good effort covering {topic}, but some of the claims need stronger evidence to back them up.",
    "A few factual issues in the {topic} segment that should probably be corrected.",
    "The argument around {topic} doesn't fully hold up under scrutiny. Here's why...",
    "Appreciate the attempt at covering {topic}, but the conclusion feels rushed.",
    "Some valid points on {topic}, but the framing could be more balanced overall.",
    "I think the {topic} section oversimplifies a really complex issue. Worth revisiting.",
]

ANALYTICAL_TEMPLATES = [
    "Breaking down {topic}: the key takeaway here is the relationship between cause and effect.",
    "From a technical standpoint, {topic} raises several important considerations worth examining.",
    "The data presented on {topic} suggests an interesting trend that deserves further analysis.",
    "Analyzing the arguments for {topic} — the logical framework here is structured around three pillars.",
    "A closer look at {topic} reveals layers of complexity that the video handles well.",
    "The methodology used to explain {topic} is sound, though alternative approaches exist.",
    "From a research perspective, {topic} intersects with several related domains worth exploring.",
    "The correlation between {topic} and its broader implications is well-articulated here.",
    "Deconstructing the {topic} argument: premises are solid, but the conclusion needs more support.",
    "An evidence-based review of {topic} confirms some points while raising new questions.",
]

PROMOTIONAL_TEMPLATES = [
    "Everyone needs to watch this video about {topic}! Share it with your friends! 🚀",
    "This is THE definitive guide on {topic}. Don't miss out — like and subscribe! 🔔",
    "If you're interested in {topic}, this is the only video you need. Absolute must-watch!",
    "Just discovered this amazing breakdown of {topic}. Already shared it with my entire team!",
    "Stop scrolling! This video on {topic} will change how you think about everything. 💡",
    "Tag someone who needs to see this {topic} explanation! Game-changing content right here.",
    "This channel is seriously underrated. Their take on {topic} is next level. Subscribe NOW! 📢",
    "Best {topic} content on the platform, hands down. Hit that like button! 👍",
    "I keep coming back to this {topic} video. It's that good. Share it everywhere!",
    "If this video on {topic} doesn't blow your mind, nothing will. Must watch! 🌟",
]

TONE_MAP = {
    "supportive": SUPPORTIVE_TEMPLATES,
    "critical": CRITICAL_TEMPLATES,
    "analytical": ANALYTICAL_TEMPLATES,
    "promotional": PROMOTIONAL_TEMPLATES,
}


def extract_topics(transcript: str) -> List[str]:
    """Extract key topics/phrases from the transcript text."""
    # Clean and normalize
    text = re.sub(r'[^\w\s]', '', transcript.lower())
    words = text.split()

    # Remove common stop words
    stop_words = {
        'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
        'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
        'should', 'may', 'might', 'shall', 'can', 'need', 'dare', 'ought',
        'used', 'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from',
        'as', 'into', 'through', 'during', 'before', 'after', 'above',
        'below', 'between', 'out', 'off', 'over', 'under', 'again',
        'further', 'then', 'once', 'here', 'there', 'when', 'where', 'why',
        'how', 'all', 'both', 'each', 'few', 'more', 'most', 'other', 'some',
        'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than',
        'too', 'very', 'just', 'because', 'but', 'and', 'or', 'if', 'while',
        'about', 'up', 'that', 'this', 'it', 'its', 'i', 'me', 'my', 'we',
        'our', 'you', 'your', 'he', 'him', 'his', 'she', 'her', 'they',
        'them', 'their', 'what', 'which', 'who', 'whom', 'these', 'those',
        'am', 'im', 'dont', 'also', 'like', 'well', 'really', 'get', 'got',
        'going', 'go', 'know', 'think', 'make', 'see', 'look', 'say',
        'said', 'come', 'want', 'give', 'take', 'thing', 'things', 'much',
        'even', 'still', 'way', 'yeah', 'yes', 'okay', 'right',
    }

    # Extract meaningful words
    meaningful = [w for w in words if w not in stop_words and len(w) > 3]

    # Build bigrams for better topic extraction
    bigrams = []
    for i in range(len(meaningful) - 1):
        bigrams.append(f"{meaningful[i]} {meaningful[i+1]}")

    # Count word frequency
    word_freq: Dict[str, int] = {}
    for w in meaningful:
        word_freq[w] = word_freq.get(w, 0) + 1

    # Sort by frequency and take top topics
    sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
    top_words = [w for w, _ in sorted_words[:10]]

    # Combine single words and bigrams for variety
    topics = list(set(top_words[:5] + bigrams[:3]))

    if not topics:
        topics = ["this topic", "the content", "this subject"]

    return topics


def generate_comments(
    transcript: str,
    tones: List[str],
    count: int = 5,
) -> Dict[str, List[str]]:
    """
    Generate context-aware comments for a video transcript.

    Args:
        transcript: The video transcript text.
        tones: List of tones to generate comments for.
        count: Number of comments per tone.

    Returns:
        Dictionary mapping tone names to lists of generated comments.
    """
    topics = extract_topics(transcript)
    results: Dict[str, List[str]] = {}

    for tone in tones:
        tone_key = tone.lower().strip()
        templates = TONE_MAP.get(tone_key, SUPPORTIVE_TEMPLATES)

        comments = []
        used_templates = set()

        for _ in range(min(count, len(templates))):
            # Pick a template we haven't used yet
            available = [t for i, t in enumerate(templates) if i not in used_templates]
            if not available:
                available = templates  # Reset if exhausted
                used_templates.clear()

            template = random.choice(available)
            used_templates.add(templates.index(template))

            # Pick a random topic
            topic = random.choice(topics)
            comment = template.format(topic=topic)
            comments.append(comment)

        results[tone_key] = comments

    return results
