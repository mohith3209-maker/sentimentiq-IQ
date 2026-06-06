from dotenv import load_dotenv
load_dotenv()

import os
import re
import random
import requests
from collections import Counter

from textblob import TextBlob
from flask import Flask, render_template, request, jsonify, url_for
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token
from googleapiclient.discovery import build
from authlib.integrations.flask_client import OAuth

from models.database import init_db
from routes.auth_routes import auth_bp
from routes.dashboard_routes import dashboard_bp
from routes.compare_routes import compare_bp
from routes.social_routes import social_bp


app = Flask(__name__, template_folder="templates", static_folder="static")

app.secret_key = os.getenv("FLASK_SECRET_KEY", "sentimentiq-flask-secret-key")

app.config["JWT_SECRET_KEY"] = os.getenv(
    "JWT_SECRET_KEY",
    "sentimentiq-super-secret-key-2025"
)
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 86400

GNEWS_API_KEY = os.getenv("GNEWS_API_KEY")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

CORS(app, resources={r"/api/*": {"origins": "*"}})

jwt = JWTManager(app)
oauth = OAuth(app)

google = oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"}
)

app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(compare_bp)
app.register_blueprint(social_bp)


@app.route("/")
def welcome():
    return render_template("welcome.html")


@app.route("/home")
def home():
    return render_template("index.html")


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/register")
def register_page():
    return render_template("register.html")


@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")


@app.route("/compare")
def compare_page():
    return render_template("compare.html")


@app.route("/connect")
def connect_page():
    return render_template("connect.html")


@app.route("/social-dashboard")
def social_dashboard_page():
    return render_template("social_dashboard.html")


@app.route("/youtube-analyzer")
def youtube_analyzer():
    return render_template("youtube_analyzer.html")


@app.route("/test-env")
def test_env():
    return jsonify({
        "google_client_id_loaded": bool(GOOGLE_CLIENT_ID),
        "google_client_secret_loaded": bool(GOOGLE_CLIENT_SECRET),
        "gnews_api_key_loaded": bool(GNEWS_API_KEY),
        "youtube_api_key_loaded": bool(YOUTUBE_API_KEY)
    })


@app.route("/google-login")
def google_login():
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        return "Google OAuth keys not configured. Check .env file.", 500

    redirect_uri = url_for("google_callback", _external=True)
    return google.authorize_redirect(redirect_uri)


@app.route("/google-callback")
def google_callback():
    try:
        token = google.authorize_access_token()
        user_info = token.get("userinfo")

        if not user_info:
            user_info = google.get(
                "https://openidconnect.googleapis.com/v1/userinfo"
            ).json()

        email = user_info.get("email")
        name = user_info.get("name") or email
        picture = user_info.get("picture") or ""

        access_token = create_access_token(identity=email)

        safe_name = name.replace('"', "")
        safe_email = email.replace('"', "")
        safe_picture = picture.replace('"', "")

        return f"""
        <!DOCTYPE html>
        <html>
        <body>
            <script>
                localStorage.setItem("access_token", "{access_token}");
                localStorage.setItem("user", JSON.stringify({{
                    username: "{safe_name}",
                    email: "{safe_email}",
                    picture: "{safe_picture}",
                    login_type: "google"
                }}));
                window.location.href = "/dashboard";
            </script>
        </body>
        </html>
        """

    except Exception as e:
        return f"Google login failed: {str(e)}", 500


def extract_video_id(url):
    patterns = [
        r"v=([^&]+)",
        r"youtu\.be/([^?&]+)",
        r"shorts/([^?&]+)",
        r"embed/([^?&]+)"
    ]

    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)

    return None


def get_youtube_video_details(video_id):
    if not YOUTUBE_API_KEY:
        return None

    youtube = build(
        "youtube",
        "v3",
        developerKey=YOUTUBE_API_KEY,
        cache_discovery=False
    )

    response = youtube.videos().list(
        part="snippet,statistics",
        id=video_id
    ).execute()

    if not response.get("items"):
        return None

    video = response["items"][0]
    snippet = video.get("snippet", {})
    stats = video.get("statistics", {})

    return {
        "title": snippet.get("title", "Unknown Title"),
        "channel": snippet.get("channelTitle", "Unknown Channel"),
        "thumbnail": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
        "views": stats.get("viewCount", 0),
        "likes": stats.get("likeCount", 0)
    }


def get_youtube_comments(video_id):
    if not YOUTUBE_API_KEY:
        return []

    youtube = build(
        "youtube",
        "v3",
        developerKey=YOUTUBE_API_KEY,
        cache_discovery=False
    )

    comments = []

    try:
        request_data = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=100,
            textFormat="plainText"
        )

        response = request_data.execute()

        for item in response.get("items", []):
            text = item["snippet"]["topLevelComment"]["snippet"]["textDisplay"]
            comments.append(text)

    except Exception:
        return []

    return comments


@app.route("/api/analyze-youtube", methods=["POST"])
def analyze_youtube():
    if not YOUTUBE_API_KEY:
        return jsonify({"error": "YOUTUBE_API_KEY missing in .env"}), 500

    data = request.get_json() or {}
    url = data.get("url", "").strip()

    if not url:
        return jsonify({"error": "YouTube URL required"}), 400

    video_id = extract_video_id(url)

    if not video_id:
        return jsonify({"error": "Invalid YouTube URL"}), 400

    try:
        video_info = get_youtube_video_details(video_id)

        if not video_info:
            return jsonify({"error": "Video not found"}), 404

        comments = get_youtube_comments(video_id)

        positive = 0
        negative = 0
        neutral = 0
        analyzed_comments = []

        for comment in comments:
            polarity = TextBlob(comment).sentiment.polarity

            if polarity > 0.1:
                sentiment = "positive"
                positive += 1
            elif polarity < -0.1:
                sentiment = "negative"
                negative += 1
            else:
                sentiment = "neutral"
                neutral += 1

            analyzed_comments.append({
                "text": comment,
                "sentiment": sentiment,
                "score": round(polarity, 2)
            })

        total = len(comments)

        return jsonify({
            "title": video_info["title"],
            "channel": video_info["channel"],
            "thumbnail": video_info["thumbnail"],
            "views": video_info["views"],
            "likes": video_info["likes"],
            "positive_pct": round((positive / total) * 100, 1) if total else 0,
            "negative_pct": round((negative / total) * 100, 1) if total else 0,
            "neutral_pct": round((neutral / total) * 100, 1) if total else 0,
            "total_comments": total,
            "keywords": ["YouTube", "Video", "Comments", "Sentiment", "Analysis"],
            "comments": analyzed_comments[:50]
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/realtime-analyze", methods=["POST"])
def realtime_analyze():
    if not GNEWS_API_KEY:
        return jsonify({"error": "GNEWS_API_KEY missing in .env"}), 500

    data = request.get_json() or {}
    topic = data.get("topic", "").strip()

    if not topic:
        return jsonify({"error": "Topic required"}), 400

    params = {
        "q": topic,
        "lang": "en",
        "max": 20,
        "apikey": GNEWS_API_KEY
    }

    try:
        response = requests.get(
            "https://gnews.io/api/v4/search",
            params=params,
            timeout=10
        )
        news_data = response.json()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    articles = news_data.get("articles", [])

    positive = 0
    negative = 0
    neutral = 0
    comments = []
    all_words = []

    for article in articles:
        title = article.get("title") or ""
        desc = article.get("description") or ""
        text = f"{title} {desc}".strip()

        if not text:
            continue

        polarity = TextBlob(text).sentiment.polarity

        if polarity > 0.1:
            positive += 1
            sentiment = "positive"
        elif polarity < -0.1:
            negative += 1
            sentiment = "negative"
        else:
            neutral += 1
            sentiment = "neutral"

        comments.append({
            "text": title,
            "sentiment": sentiment,
            "score": round(polarity, 2)
        })

        all_words.extend(re.findall(r"\b[a-zA-Z]{4,}\b", text.lower()))

    total = positive + negative + neutral

    if total == 0:
        return jsonify({
            "topic": topic,
            "positive_pct": 0,
            "negative_pct": 0,
            "neutral_pct": 0,
            "engagement_rate": 0,
            "total": 0,
            "virality_score": 0,
            "dominant_emotion": "neutral",
            "emotions": {
                "happy": 0,
                "excited": 0,
                "neutral": 0,
                "sad": 0,
                "angry": 0
            },
            "insights": [
                {"icon": "⚠️", "text": f"No realtime news found for {topic}. Try another topic."}
            ],
            "keywords": [],
            "timeline": [
                {"day": "Mon", "positive": 0, "negative": 0},
                {"day": "Tue", "positive": 0, "negative": 0},
                {"day": "Wed", "positive": 0, "negative": 0},
                {"day": "Thu", "positive": 0, "negative": 0},
                {"day": "Fri", "positive": 0, "negative": 0},
                {"day": "Sat", "positive": 0, "negative": 0},
                {"day": "Sun", "positive": 0, "negative": 0}
            ],
            "comments": []
        })

    positive_pct = round((positive / total) * 100, 1)
    negative_pct = round((negative / total) * 100, 1)
    neutral_pct = round((neutral / total) * 100, 1)

    if positive >= negative and positive >= neutral:
        dominant_emotion = "happy"
    elif negative >= positive and negative >= neutral:
        dominant_emotion = "angry"
    else:
        dominant_emotion = "neutral"

    virality_score = min(total * 10, 100)
    engagement_rate = round((total / 10) * 100, 1)

    stop_words = {
        "this", "that", "with", "from", "have", "will", "your", "about",
        "they", "their", "more", "when", "what", "were", "been", "into",
        "than", "then", "also", "over", "after", "before", "news", "says"
    }

    word_counts = Counter(w for w in all_words if w not in stop_words)

    keywords = [
        {
            "word": word,
            "count": count,
            "sentiment": "positive",
            "size": min(34, 14 + count * 3)
        }
        for word, count in word_counts.most_common(20)
    ]

    return jsonify({
        "topic": topic,
        "positive_pct": positive_pct,
        "negative_pct": negative_pct,
        "neutral_pct": neutral_pct,
        "engagement_rate": engagement_rate,
        "total": total,
        "virality_score": virality_score,
        "dominant_emotion": dominant_emotion,
        "emotions": {
            "happy": positive,
            "excited": max(0, positive // 2),
            "neutral": neutral,
            "sad": max(0, negative // 2),
            "angry": negative
        },
        "insights": [
            {"icon": "💡", "text": f"Realtime news data for {topic} has been analyzed."},
            {"icon": "📊", "text": f"Positive sentiment is {positive_pct}% and negative sentiment is {negative_pct}%."},
            {"icon": "🔥", "text": f"Virality score is {virality_score}/100 based on latest article activity."}
        ],
        "keywords": keywords,
        "timeline": [
            {"day": "Mon", "positive": max(0, positive_pct - 6), "negative": negative_pct + 2},
            {"day": "Tue", "positive": max(0, positive_pct - 3), "negative": negative_pct + 1},
            {"day": "Wed", "positive": positive_pct, "negative": negative_pct},
            {"day": "Thu", "positive": min(100, positive_pct + 2), "negative": max(0, negative_pct - 1)},
            {"day": "Fri", "positive": min(100, positive_pct + 5), "negative": max(0, negative_pct - 2)},
            {"day": "Sat", "positive": positive_pct, "negative": negative_pct},
            {"day": "Sun", "positive": positive_pct, "negative": negative_pct}
        ],
        "comments": comments
    })


@app.route("/api/analyze-meme", methods=["POST"])
def analyze_meme():
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded"}), 400

    return jsonify({
        "humor_score": random.randint(60, 100),
        "virality_score": random.randint(50, 100),
        "sentiment": random.choice(["Positive", "Neutral", "Negative"]),
        "audience": random.choice(["Students", "Youth", "General Public"])
    })


@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "SentimentIQ",
        "version": "1.0.0"
    }), 200


@jwt.unauthorized_loader
def unauthorized_callback(error):
    return jsonify({"error": "Authentication required. Please log in."}), 401


@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    return jsonify({"error": "Session expired. Please log in again."}), 401


@jwt.invalid_token_loader
def invalid_token_callback(error):
    return jsonify({"error": "Invalid token. Please log in again."}), 422


if __name__ == "__main__":
    init_db()

    print("GOOGLE_CLIENT_ID LOADED:", bool(GOOGLE_CLIENT_ID))
    print("GOOGLE_CLIENT_SECRET LOADED:", bool(GOOGLE_CLIENT_SECRET))
    print("GNEWS_API_KEY LOADED:", bool(GNEWS_API_KEY))
    print("YOUTUBE_API_KEY LOADED:", bool(YOUTUBE_API_KEY))

    print("🚀 SentimentIQ is running at http://127.0.0.1:5001")
    app.run(debug=True, host="0.0.0.0", port=5001)