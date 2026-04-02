#!/usr/bin/env python3
"""
parse_openclaw_tweets.py
Parse TWITTER_RECENT_SEARCH offload JSON for OpenClaw daily monitoring.
Usage: python parse_openclaw_tweets.py <result_json_path>
"""

import json
import sys
import re
from collections import defaultdict

def load_data(filepath):
    with open(filepath, "r") as f:
        raw = json.load(f)

    # Structure: raw.data.results[0].response.data  (COMPOSIO multi-execute offload)
    # Fallback: raw.data.data  or  raw.data  (direct)
    tweets, includes = [], {}
    outer = raw.get("data", raw)

    if isinstance(outer, dict) and "results" in outer:
        # COMPOSIO multi-execute offload format
        for result in outer.get("results", []):
            resp = result.get("response", {})
            inner = resp.get("data", {})
            if isinstance(inner, dict):
                tweets.extend(inner.get("data", []))
                inc = inner.get("includes", {})
                includes.setdefault("users", [])
                includes["users"].extend(inc.get("users", []))
    elif isinstance(outer, dict) and "data" in outer:
        tweets = outer.get("data", [])
        includes = outer.get("includes", {})
    elif isinstance(outer, list):
        tweets = outer

    users = {u["id"]: u for u in includes.get("users", [])}
    return tweets, users

def get_engagement(m):
    return m.get("like_count", 0) + m.get("retweet_count", 0) + m.get("reply_count", 0)

# ── Keyword categories ────────────────────────────────────────────
USE_CASE_PATTERNS = [
    r"using openclaw", r"openclaw helped", r"openclaw built", r"openclaw agent",
    r"set up.*openclaw", r"openclaw.*workflow", r"openclaw.*automat",
    r"built.*openclaw", r"running openclaw", r"deploy.*openclaw",
]
COMPLAINT_PATTERNS = [
    r"frustrated", r"doesn.t work", r"broken", r"not working", r"error",
    r"agent stall", r"memory loss", r"amnesia", r"forgot", r"token cost",
    r"too expensive", r"data delet", r"soul\.md", r"identity\.md",
    r"auth.*fail", r"token refresh", r"fail.*closed", r"exec.*approval",
    r"wasted", r"broke", r"crash", r"can.t", r"unable to", r"bug",
    r"terrible", r"awful", r"useless", r"slow", r"laggy",
    r"credit.*loss", r"costing.*credit", r"burned.*token",
]
KNOWN_WEAKNESS_PATTERNS = {
    "auth_friction":     [r"auth.*fail", r"authentication", r"oauth"],
    "token_refresh":     [r"token refresh", r"refresh.*fail"],
    "agent_amnesia":     [r"memory loss", r"amnesia", r"forgot", r"credit.*loss", r"costing.*credit"],
    "token_cost":        [r"token cost", r"too expensive", r"burned.*token", r"credit"],
    "data_deletion":     [r"data delet", r"lost.*data", r"delet.*data"],
    "config_confusion":  [r"soul\.md", r"identity\.md", r"config.*confus"],
    "agent_stalling":    [r"agent stall", r"stalling", r"stopping", r"crash.*zero"],
    "exec_approval":     [r"exec.*approval", r"exec.*blocked"],
    "breaking_change":   [r"broke", r"broken", r"not working", r"fail.*closed"],
}

def match_any(text, patterns):
    t = text.lower()
    return any(re.search(p, t) for p in patterns)

def match_weakness(text):
    t = text.lower()
    hits = []
    for name, patterns in KNOWN_WEAKNESS_PATTERNS.items():
        if any(re.search(p, t) for p in patterns):
            hits.append(name)
    return hits

def analyze(filepath):
    tweets, users = load_data(filepath)

    total = len(tweets)
    total_likes = total_rt = total_replies = 0
    high_eng = []       # > 10 engagements
    kol_tweets = []     # author followers >= 5000
    use_cases = []
    complaints = []
    weakness_hits = defaultdict(list)

    for t in tweets:
        text = t.get("text", "")
        m = t.get("public_metrics", {})
        eng = get_engagement(m)
        total_likes   += m.get("like_count", 0)
        total_rt      += m.get("retweet_count", 0)
        total_replies += m.get("reply_count", 0)

        author_id = t.get("author_id")
        user = users.get(author_id, {})
        handle = user.get("username", author_id)
        followers = user.get("public_metrics", {}).get("followers_count", 0)

        entry = {
            "id": t.get("id"),
            "handle": handle,
            "followers": followers,
            "text": text,
            "engagement": eng,
            "likes": m.get("like_count", 0),
            "retweets": m.get("retweet_count", 0),
            "replies": m.get("reply_count", 0),
            "created_at": t.get("created_at", ""),
        }

        if eng > 10:
            high_eng.append(entry)
        if followers >= 5000:
            kol_tweets.append(entry)
        if match_any(text, USE_CASE_PATTERNS):
            use_cases.append(entry)
        if match_any(text, COMPLAINT_PATTERNS):
            complaints.append(entry)
            for w in match_weakness(text):
                weakness_hits[w].append(entry)

    total_eng = total_likes + total_rt + total_replies
    avg_eng = round(total_eng / total, 2) if total else 0.0
    high_eng.sort(key=lambda x: x["engagement"], reverse=True)
    kol_tweets.sort(key=lambda x: x["followers"], reverse=True)

    result = {
        "total_tweets": total,
        "total_engagement": total_eng,
        "total_likes": total_likes,
        "total_retweets": total_rt,
        "total_replies": total_replies,
        "avg_engagement": avg_eng,
        "high_engagement_count": len(high_eng),
        "kol_count": len(kol_tweets),
        "use_case_count": len(use_cases),
        "complaint_count": len(complaints),
        "high_engagement": high_eng[:10],
        "kol_tweets": kol_tweets[:15],
        "use_cases": use_cases[:10],
        "complaints": complaints[:20],
        "weakness_hits": {k: v[:5] for k, v in weakness_hits.items()},
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: parse_openclaw_tweets.py <result_json_path>", file=sys.stderr)
        sys.exit(1)
    analyze(sys.argv[1])
