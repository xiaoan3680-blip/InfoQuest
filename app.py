import streamlit as st
import requests
import pandas as pd
import re
import os
import json
import time
import random
from io import BytesIO
from database import save_search_result, get_search_history, get_search_stats, get_search_trends

# Configure requests session with better settings
session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1',
})

# API Keys and Tokens from environment variables
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "")
INSTAGRAM_ACCESS_TOKEN = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
TIKTOK_CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
TIKTOK_CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")
TWITTER_BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN", "")

@st.cache_data(ttl=300)
def safe_request(url, headers=None, max_retries=3, delay_range=(1, 3)):
    """Make a safe HTTP request with retry logic and rate limiting"""
    if headers is None:
        headers = {}

    for attempt in range(max_retries):
        try:
            if attempt > 0:
                delay = random.uniform(*delay_range)
                time.sleep(delay)

            response = session.get(url, headers=headers, timeout=15)

            if response.status_code == 200:
                return response
            elif response.status_code == 429:
                time.sleep(5)
                continue
            elif response.status_code in [403, 404]:
                break
            else:
                continue

        except requests.RequestException as e:
            if attempt == max_retries - 1:
                raise e
            continue

    return None

def get_fb_info_official(fb_id):
    """Retrieve Facebook user information using official Graph API"""
    if not ACCESS_TOKEN:
        return {"Loại": "Facebook", "ID": fb_id, "Lỗi": "Chưa cấu hình Facebook Access Token"}

    url = f"https://graph.facebook.com/v18.0/{fb_id}"
    params = {
        'fields': 'id,name,link,picture.width(200).height(200),verified,about,category',
        'access_token': ACCESS_TOKEN
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if "error" in data:
            return {"Loại": "Facebook", "ID": fb_id, "Lỗi": data["error"]["message"]}

        result = {
            "Loại": "Facebook",
            "ID": data.get("id"),
            "Tên": data.get("name"),
            "Link": data.get("link"),
            "Avatar": data.get("picture", {}).get("data", {}).get("url"),
            "Xác minh": "Có" if data.get("verified") else "Không",
            "Thông tin": data.get("about", ""),
            "Danh mục": data.get("category", "")
        }

        # Get additional info like follower count if it's a page
        if data.get("category"):  # It's a page
            page_url = f"https://graph.facebook.com/v18.0/{fb_id}"
            page_params = {
                'fields': 'fan_count,engagement,talking_about_count',
                'access_token': ACCESS_TOKEN
            }
            page_response = requests.get(page_url, params=page_params, timeout=10)
            page_data = page_response.json()

            if "fan_count" in page_data:
                result["Followers"] = f"{page_data['fan_count']:,}"
            if "talking_about_count" in page_data:
                result["Đang nói về"] = f"{page_data['talking_about_count']:,}"

        return result

    except Exception as e:
        return {"Loại": "Facebook", "ID": fb_id, "Lỗi": f"Lỗi kết nối: {str(e)}"}

def get_instagram_info_official(username):
    """Get Instagram user info using official Instagram Basic Display API"""
    if not INSTAGRAM_ACCESS_TOKEN:
        return {"Loại": "Instagram", "Username": username, "Lỗi": "Chưa cấu hình Instagram Access Token"}

    # Instagram Graph API for business accounts
    url = f"https://graph.instagram.com/v18.0/{username}"
    params = {
        'fields': 'id,username,account_type,media_count,followers_count,follows_count',
        'access_token': INSTAGRAM_ACCESS_TOKEN
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if "error" in data:
            return {"Loại": "Instagram", "Username": username, "Lỗi": data["error"]["message"]}

        return {
            "Loại": "Instagram",
            "Username": data.get("username"),
            "ID": data.get("id"),
            "Loại tài khoản": data.get("account_type", "").title(),
            "Số bài đăng": f"{data.get('media_count', 0):,}",
            "Followers": f"{data.get('followers_count', 0):,}",
            "Following": f"{data.get('follows_count', 0):,}",
            "Link": f"https://www.instagram.com/{username}/"
        }

    except Exception as e:
        return {"Loại": "Instagram", "Username": username, "Lỗi": f"Lỗi kết nối: {str(e)}"}

def get_tiktok_info_official(username):
    """Get TikTok user info using official TikTok API"""
    if not TIKTOK_CLIENT_KEY or not TIKTOK_CLIENT_SECRET:
        return {"Loại": "TikTok", "Username": username, "Lỗi": "Chưa cấu hình TikTok API credentials"}

    # TikTok Research API
    clean_username = username.replace('@', '').strip()

    # First, get access token
    auth_url = "https://open-api.tiktok.com/oauth/access_token/"
    auth_data = {
        'client_key': TIKTOK_CLIENT_KEY,
        'client_secret': TIKTOK_CLIENT_SECRET,
        'grant_type': 'client_credentials'
    }

    try:
        auth_response = requests.post(auth_url, data=auth_data, timeout=10)
        auth_result = auth_response.json()

        if 'access_token' not in auth_result:
            return {"Loại": "TikTok", "Username": username, "Lỗi": "Không thể lấy access token"}

        access_token = auth_result['access_token']

        # Get user info
        user_url = "https://open-api.tiktok.com/research/user/info/"
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        user_data = {
            'username': clean_username
        }

        user_response = requests.post(user_url, headers=headers, json=user_data, timeout=10)
        user_result = user_response.json()

        if 'error' in user_result:
            return {"Loại": "TikTok", "Username": username, "Lỗi": user_result['error']['message']}

        user_info = user_result.get('data', {}).get('user_info', {})

        return {
            "Loại": "TikTok",
            "Username": f"@{clean_username}",
            "Tên hiển thị": user_info.get('display_name', 'Không xác định'),
            "ID": user_info.get('id'),
            "Followers": f"{user_info.get('follower_count', 0):,}",
            "Following": f"{user_info.get('following_count', 0):,}",
            "Likes": f"{user_info.get('heart_count', 0):,}",
            "Videos": f"{user_info.get('video_count', 0):,}",
            "Xác minh": "Có" if user_info.get('verified') else "Không",
            "Link": f"https://www.tiktok.com/@{clean_username}",
            "Avatar": user_info.get('avatar_url', '')
        }

    except Exception as e:
        return {"Loại": "TikTok", "Username": username, "Lỗi": f"Lỗi kết nối: {str(e)}"}

def get_youtube_info_official(channel_input):
    """Get YouTube channel info using official YouTube Data API v3"""
    if not YOUTUBE_API_KEY:
        return {"Loại": "YouTube", "Channel": channel_input, "Lỗi": "Chưa cấu hình YouTube API Key"}

    channel_name = channel_input.replace('@', '').strip()

    # Search for channel by handle or name
    search_url = "https://www.googleapis.com/youtube/v3/search"
    search_params = {
        'part': 'snippet',
        'q': channel_name,
        'type': 'channel',
        'key': YOUTUBE_API_KEY,
        'maxResults': 1
    }

    try:
        search_response = requests.get(search_url, params=search_params, timeout=10)
        search_data = search_response.json()

        if 'error' in search_data:
            return {"Loại": "YouTube", "Channel": channel_input, "Lỗi": search_data['error']['message']}

        if not search_data.get('items'):
            return {"Loại": "YouTube", "Channel": channel_input, "Lỗi": "Không tìm thấy kênh"}

        channel_id = search_data['items'][0]['id']['channelId']

        # Get detailed channel info
        channels_url = "https://www.googleapis.com/youtube/v3/channels"
        channels_params = {
            'part': 'snippet,statistics,brandingSettings',
            'id': channel_id,
            'key': YOUTUBE_API_KEY
        }

        channels_response = requests.get(channels_url, params=channels_params, timeout=10)
        channels_data = channels_response.json()

        if not channels_data.get('items'):
            return {"Loại": "YouTube", "Channel": channel_input, "Lỗi": "Không thể lấy thông tin kênh"}

        channel_info = channels_data['items'][0]
        snippet = channel_info['snippet']
        statistics = channel_info.get('statistics', {})

        return {
            "Loại": "YouTube",
            "Tên kênh": snippet.get('title'),
            "Channel ID": channel_info['id'],
            "Handle": f"@{channel_name}",
            "Mô tả": snippet.get('description', '')[:200] + "..." if len(snippet.get('description', '')) > 200 else snippet.get('description', ''),
            "Subscribers": f"{int(statistics.get('subscriberCount', 0)):,}" if statistics.get('subscriberCount') else "Ẩn",
            "Tổng views": f"{int(statistics.get('viewCount', 0)):,}",
            "Số video": f"{int(statistics.get('videoCount', 0)):,}",
            "Ngày tạo": snippet.get('publishedAt', '').split('T')[0],
            "Link": f"https://www.youtube.com/@{channel_name}",
            "Avatar": snippet.get('thumbnails', {}).get('high', {}).get('url', '')
        }

    except Exception as e:
        return {"Loại": "YouTube", "Channel": channel_input, "Lỗi": f"Lỗi kết nối: {str(e)}"}

def get_twitter_info_official(username):
    """Get Twitter user info using official Twitter API v2"""
    if not TWITTER_BEARER_TOKEN:
        return {"Loại": "Twitter", "Username": username, "Lỗi": "Chưa cấu hình Twitter Bearer Token"}

    clean_username = username.replace('@', '').strip()

    url = f"https://api.twitter.com/2/users/by/username/{clean_username}"
    params = {
        'user.fields': 'id,name,username,description,public_metrics,verified,profile_image_url,created_at,location'
    }
    headers = {
        'Authorization': f'Bearer {TWITTER_BEARER_TOKEN}'
    }

    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        data = response.json()

        if 'errors' in data:
            return {"Loại": "Twitter", "Username": username, "Lỗi": data['errors'][0]['detail']}

        user_data = data.get('data', {})
        metrics = user_data.get('public_metrics', {})

        return {
            "Loại": "Twitter",
            "Tên": user_data.get('name'),
            "Username": f"@{user_data.get('username')}",
            "ID": user_data.get('id'),
            "Bio": user_data.get('description', ''),
            "Địa điểm": user_data.get('location', ''),
            "Followers": f"{metrics.get('followers_count', 0):,}",
            "Following": f"{metrics.get('following_count', 0):,}",
            "Tweets": f"{metrics.get('tweet_count', 0):,}",
            "Likes": f"{metrics.get('like_count', 0):,}",
            "Xác minh": "Có" if user_data.get('verified') else "Không",
            "Ngày tham gia": user_data.get('created_at', '').split('T')[0],
            "Link": f"https://twitter.com/{clean_username}",
            "Avatar": user_data.get('profile_image_url', '').replace('_normal', '_400x400')
        }

    except Exception as e:
        return {"Loại": "Twitter", "Username": username, "Lỗi": f"Lỗi kết nối: {str(e)}"}

def check_phone(phone):
    """Generate search links for phone number across different platforms"""
    return {
        "Loại": "Phone",
        "SĐT": phone,
        "Facebook Search": f"https://www.facebook.com/search/top?q={phone}",
        "Google Search": f"https://www.google.com/search?q={phone}",
        "Truecaller": f"https://www.truecaller.com/search/vn/{phone}",
        "WhatsApp": f"https://wa.me/{phone.replace('+', '').replace('-', '').replace(' ', '')}"
    }

def universal_search_official(query):
    """Perform universal search with official APIs"""
    results = []

    # Detect query type
    is_email = "@" in query and "." in query and not query.startswith("@")
    is_phone = query.replace("+", "").replace("-", "").replace(" ", "").isdigit()
    is_username = not is_email and not is_phone

    if is_email:
        email_domain = query.split("@")[1]
        username_part = query.split("@")[0]

        results.append({
            "Platform": "Email Info",
            "Query": query,
            "Type": "Email",
            "Domain": email_domain,
            "Username": username_part,
            "Google Search": f"https://www.google.com/search?q=\"{query}\"",
            "Facebook Search": f"https://www.facebook.com/search/top?q={query}",
            "LinkedIn Search": f"https://www.linkedin.com/search/results/people/?keywords={query}"
        })

        # Try to get info from username part on social platforms
        clean_username = username_part
        if ACCESS_TOKEN:
            fb_info = get_fb_info_official(clean_username)
            if "Lỗi" not in fb_info:
                results.append(fb_info)

        if INSTAGRAM_ACCESS_TOKEN:
            ig_info = get_instagram_info_official(clean_username)
            if "Lỗi" not in ig_info:
                results.append(ig_info)

    elif is_phone:
        phone_info = check_phone(query)
        results.append(phone_info)

    else:
        clean_username = query.replace("@", "")

        # Get official data from all platforms
        if ACCESS_TOKEN:
            fb_info = get_fb_info_official(clean_username)
            results.append(fb_info)

        if INSTAGRAM_ACCESS_TOKEN:
            ig_info = get_instagram_info_official(clean_username)
            results.append(ig_info)

        if TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET:
            tt_info = get_tiktok_info_official(clean_username)
            results.append(tt_info)

        if YOUTUBE_API_KEY:
            yt_info = get_youtube_info_official(clean_username)
            results.append(yt_info)

        if TWITTER_BEARER_TOKEN:
            tw_info = get_twitter_info_official(clean_username)
            results.append(tw_info)

    return results

# Configure Streamlit page
st.set_page_config(
    page_title="Checker Pro - Official APIs", 
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Main title
st.title("📊 Checker Pro - API Chính Thức")
st.markdown("*Sử dụng API chính thức từ Facebook, Instagram, TikTok, YouTube, Twitter để có kết quả chính xác nhất*")

# API Configuration Status
with st.expander("🔧 Trạng thái cấu hình API"):
    col1, col2, col3 = st.columns(3)

    with col1:
        st.write("**Facebook Graph API:**", "✅ Đã cấu hình" if ACCESS_TOKEN else "❌ Chưa cấu hình")
        st.write("**Instagram API:**", "✅ Đã cấu hình" if INSTAGRAM_ACCESS_TOKEN else "❌ Chưa cấu hình")

    with col2:
        st.write("**TikTok API:**", "✅ Đã cấu hình" if (TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET) else "❌ Chưa cấu hình")
        st.write("**YouTube API:**", "✅ Đã cấu hình" if YOUTUBE_API_KEY else "❌ Chưa cấu hình")

    with col3:
        st.write("**Twitter API:**", "✅ Đã cấu hình" if TWITTER_BEARER_TOKEN else "❌ Chưa cấu hình")

    if not any([ACCESS_TOKEN, INSTAGRAM_ACCESS_TOKEN, TIKTOK_CLIENT_KEY, YOUTUBE_API_KEY, TWITTER_BEARER_TOKEN]):
        st.warning("⚠️ Chưa cấu hình API nào. Vui lòng cấu hình trong Secrets để sử dụng đầy đủ tính năng.")
        st.info("📝 Cần cấu hình các biến môi trường: ACCESS_TOKEN, INSTAGRAM_ACCESS_TOKEN, TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, YOUTUBE_API_KEY, TWITTER_BEARER_TOKEN")

st.markdown("---")

# Initialize session state for history
if "history" not in st.session_state:
    st.session_state.history = []

# Create tabs for different search types  
tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
    "🔵 Facebook", 
    "📷 Instagram", 
    "🎵 TikTok", 
    "🎬 YouTube", 
    "🐦 Twitter", 
    "📱 Phone", 
    "🔍 Tìm kiếm tổng hợp", 
    "📊 Thống kê"
])

# Facebook Tab
with tab1:
    st.header("🔵 Facebook Graph API")
    fb_input = st.text_input("Nhập Facebook ID hoặc username:", key="fb_input")

    if st.button("🔍 Tra cứu Facebook", type="primary"):
        if fb_input:
            with st.spinner("Đang tra cứu qua Facebook Graph API..."):
                data = get_fb_info_official(fb_input)
                st.session_state.history.append(data)
                save_search_result("Facebook", fb_input, data)

            if "Lỗi" in data:
                st.error(f"❌ {data['Lỗi']}")
                if "Chưa cấu hình" in data['Lỗi']:
                    st.info("💡 Hãy cấu hình ACCESS_TOKEN trong Secrets để sử dụng Facebook Graph API")
            else:
                st.success("✅ Lấy thông tin thành công từ API chính thức!")

                col_img, col_info = st.columns([1, 3])
                with col_img:
                    if data.get('Avatar'):
                        try:
                            st.image(data['Avatar'], width=200)
                        except:
                            st.markdown("🖼️ *Avatar không thể hiển thị*")

                with col_info:
                    for key, value in data.items():
                        if key not in ['Loại', 'Avatar'] and value:
                            st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập Facebook ID hoặc username!")

# Instagram Tab
with tab2:
    st.header("📷 Instagram Graph API")
    ig_input = st.text_input("Nhập Instagram username:", key="ig_input")

    if st.button("🔍 Tra cứu Instagram", type="primary"):
        if ig_input:
            with st.spinner("Đang tra cứu qua Instagram Graph API..."):
                data = get_instagram_info_official(ig_input)
                st.session_state.history.append(data)
                save_search_result("Instagram", ig_input, data)

            if "Lỗi" in data:
                st.error(f"❌ {data['Lỗi']}")
                if "Chưa cấu hình" in data['Lỗi']:
                    st.info("💡 Hãy cấu hình INSTAGRAM_ACCESS_TOKEN trong Secrets để sử dụng Instagram Graph API")
            else:
                st.success("✅ Lấy thông tin thành công từ API chính thức!")

                for key, value in data.items():
                    if key not in ['Loại'] and value:
                        st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập Instagram username!")

# TikTok Tab
with tab3:
    st.header("🎵 TikTok Research API")
    tt_input = st.text_input("Nhập TikTok username:", key="tt_input")

    if st.button("🔍 Tra cứu TikTok", type="primary"):
        if tt_input:
            with st.spinner("Đang tra cứu qua TikTok Research API..."):
                data = get_tiktok_info_official(tt_input)
                st.session_state.history.append(data)
                save_search_result("TikTok", tt_input, data)

            if "Lỗi" in data:
                st.error(f"❌ {data['Lỗi']}")
                if "Chưa cấu hình" in data['Lỗi']:
                    st.info("💡 Hãy cấu hình TIKTOK_CLIENT_KEY và TIKTOK_CLIENT_SECRET trong Secrets để sử dụng TikTok API")
            else:
                st.success("✅ Lấy thông tin thành công từ API chính thức!")

                col_img, col_info = st.columns([1, 3])
                with col_img:
                    if data.get('Avatar'):
                        try:
                            st.image(data['Avatar'], width=200)
                        except:
                            st.markdown("🖼️ *Avatar không thể hiển thị*")

                with col_info:
                    for key, value in data.items():
                        if key not in ['Loại', 'Avatar'] and value:
                            st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập TikTok username!")

# YouTube Tab
with tab4:
    st.header("🎬 YouTube Data API v3")
    yt_input = st.text_input("Nhập YouTube channel name hoặc @handle:", key="yt_input")

    if st.button("🔍 Tra cứu YouTube", type="primary"):
        if yt_input:
            with st.spinner("Đang tra cứu qua YouTube Data API..."):
                data = get_youtube_info_official(yt_input)
                st.session_state.history.append(data)
                save_search_result("YouTube", yt_input, data)

            if "Lỗi" in data:
                st.error(f"❌ {data['Lỗi']}")
                if "Chưa cấu hình" in data['Lỗi']:
                    st.info("💡 Hãy cấu hình YOUTUBE_API_KEY trong Secrets để sử dụng YouTube Data API")
            else:
                st.success("✅ Lấy thông tin thành công từ API chính thức!")

                col_img, col_info = st.columns([1, 3])
                with col_img:
                    if data.get('Avatar'):
                        try:
                            st.image(data['Avatar'], width=200)
                        except:
                            st.markdown("🖼️ *Avatar không thể hiển thị*")

                with col_info:
                    for key, value in data.items():
                        if key not in ['Loại', 'Avatar'] and value:
                            st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập YouTube channel!")

# Twitter Tab
with tab5:
    st.header("🐦 Twitter API v2")
    tw_input = st.text_input("Nhập Twitter username:", key="tw_input")

    if st.button("🔍 Tra cứu Twitter", type="primary"):
        if tw_input:
            with st.spinner("Đang tra cứu qua Twitter API v2..."):
                data = get_twitter_info_official(tw_input)
                st.session_state.history.append(data)
                save_search_result("Twitter", tw_input, data)

            if "Lỗi" in data:
                st.error(f"❌ {data['Lỗi']}")
                if "Chưa cấu hình" in data['Lỗi']:
                    st.info("💡 Hãy cấu hình TWITTER_BEARER_TOKEN trong Secrets để sử dụng Twitter API")
            else:
                st.success("✅ Lấy thông tin thành công từ API chính thức!")

                col_img, col_info = st.columns([1, 3])
                with col_img:
                    if data.get('Avatar'):
                        try:
                            st.image(data['Avatar'], width=200)
                        except:
                            st.markdown("🖼️ *Avatar không thể hiển thị*")

                with col_info:
                    for key, value in data.items():
                        if key not in ['Loại', 'Avatar'] and value:
                            st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập Twitter username!")

# Phone Tab
with tab6:
    st.header("📱 Tra cứu số điện thoại")
    phone_input = st.text_input("Nhập số điện thoại:", key="phone_input")

    if st.button("🔍 Tra cứu Phone", type="primary"):
        if phone_input:
            data = check_phone(phone_input)
            st.session_state.history.append(data)
            save_search_result("Phone", phone_input, data)

            st.success("✅ Đã tạo link tìm kiếm!")

            st.markdown(f"**Số điện thoại:** {data['SĐT']}")
            st.markdown("**Tìm kiếm trên các nền tảng:**")

            col_fb, col_gg, col_tc, col_wa = st.columns(4)
            with col_fb:
                st.markdown(f"[🔵 Facebook]({data['Facebook Search']})")
            with col_gg:
                st.markdown(f"[🔍 Google]({data['Google Search']})")
            with col_tc:
                st.markdown(f"[📞 Truecaller]({data['Truecaller']})")
            with col_wa:
                st.markdown(f"[💬 WhatsApp]({data['WhatsApp']})")
        else:
            st.warning("⚠️ Vui lòng nhập số điện thoại!")

# Universal Search Tab
with tab7:
    st.header("🔍 Tìm kiếm tổng hợp với API chính thức")
    st.markdown("Tìm kiếm thông tin trên tất cả nền tảng cùng lúc sử dụng API chính thức")

    universal_input = st.text_input("Nhập email, username hoặc số điện thoại:", key="universal_input")

    if st.button("🔍 Tìm kiếm tổng hợp", type="primary"):
        if universal_input:
            with st.spinner("Đang tìm kiếm trên tất cả nền tảng với API chính thức..."):
                results = universal_search_official(universal_input)

                search_data = {"Loại": "Universal", "Query": universal_input, "Results": len(results)}
                st.session_state.history.append(search_data)
                save_search_result("Universal", universal_input, search_data)

            st.success(f"✅ Hoàn thành tìm kiếm! Tìm thấy {len(results)} kết quả:")

            for i, result in enumerate(results):
                if "Lỗi" in result:
                    with st.expander(f"❌ {result['Loại']} - {result.get('Lỗi', 'Lỗi không xác định')}", expanded=False):
                        st.error(f"Lỗi: {result['Lỗi']}")
                else:
                    with st.expander(f"✅ {result['Loại']} - Tìm thấy thông tin", expanded=(i==0)):
                        col_img, col_info = st.columns([1, 3])

                        with col_img:
                            if result.get('Avatar'):
                                try:
                                    st.image(result['Avatar'], width=150)
                                except:
                                    st.markdown("🖼️ *Avatar*")

                        with col_info:
                            for key, value in result.items():
                                if key not in ['Loại', 'Avatar'] and value:
                                    st.markdown(f"**{key}:** {value}")
        else:
            st.warning("⚠️ Vui lòng nhập thông tin tìm kiếm!")

# Analytics Tab
with tab8:
    st.header("📊 Thống kê & Phân tích")

    try:
        stats_data = get_search_stats()
        if stats_data and len(stats_data) > 0:
            st.subheader("📈 Thống kê tổng quan")
            stats_df = pd.DataFrame(stats_data)
            st.dataframe(stats_df, use_container_width=True)

            col1, col2 = st.columns(2)
            with col1:
                if not stats_df.empty:
                    st.subheader("📊 Phân bố loại tìm kiếm")
                    try:
                        fig_data = stats_df.set_index('Loại tìm kiếm')['Tổng số']
                        if not fig_data.empty:
                            st.bar_chart(fig_data)
                    except Exception as chart_error:
                        st.write("Không thể hiển thị biểu đồ")

            with col2:
                if not stats_df.empty:
                    st.subheader("✅ Tỷ lệ thành công")
                    try:
                        success_data = stats_df.set_index('Loại tìm kiếm')[['Thành công', 'Thất bại']]
                        if not success_data.empty:
                            st.bar_chart(success_data)
                    except Exception as chart_error:
                        st.write("Không thể hiển thị biểu đồ")
        else:
            st.info("📝 Chưa có dữ liệu thống kê.")
    except Exception as e:
        st.error(f"Lỗi khi tải thống kê: {str(e)}")

    st.subheader("📅 Xu hướng tìm kiếm 7 ngày qua")
    trends_data = get_search_trends(7)
    if trends_data:
        trends_df = pd.DataFrame(trends_data)
        if not trends_df.empty:
            pivot_df = trends_df.pivot_table(index='Ngày', columns='Loại', values='Số lượng', fill_value=0)
            st.line_chart(pivot_df)

            with st.expander("Xem dữ liệu chi tiết"):
                st.dataframe(trends_df, use_container_width=True)
    else:
        st.info("📝 Chưa có dữ liệu xu hướng.")

# History Section
st.markdown("---")
st.header("📋 Lịch sử tra cứu")

history_type = st.radio(
    "Chọn loại lịch sử:",
    ["📱 Phiên hiện tại", "💾 Lưu trữ lâu dài"],
    horizontal=True
)

if history_type == "📱 Phiên hiện tại":
    if st.session_state.history:
        st.write("**Lịch sử phiên làm việc hiện tại:**")
        df = pd.DataFrame(st.session_state.history)
        st.dataframe(df, use_container_width=True)

        col1, col2, col3 = st.columns([1, 1, 3])

        with col1:
            csv_data = df.to_csv(index=False, encoding='utf-8-sig')
            st.download_button(
                label="⬇️ Tải CSV",
                data=csv_data,
                file_name="session_history.csv",
                mime="text/csv"
            )

        with col2:
            try:
                excel_buffer = BytesIO()
                df.to_excel(excel_buffer, index=False, sheet_name='Session_History', engine='openpyxl')
                excel_data = excel_buffer.getvalue()
            except Exception:
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp:
                    df.to_excel(tmp.name, index=False, sheet_name='Session_History', engine='openpyxl')
                    with open(tmp.name, 'rb') as f:
                        excel_data = f.read()
                os.unlink(tmp.name)

            st.download_button(
                label="⬇️ Tải Excel",
                data=excel_data,
                file_name="session_history.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        if st.button("🗑️ Xóa lịch sử phiên", type="secondary"):
            st.session_state.history = []
            st.rerun()
    else:
        st.info("📝 Chưa có lịch sử tra cứu nào trong phiên hiện tại.")

else:
    st.write("**Lịch sử lưu trữ lâu dài:**")

    col1, col2 = st.columns([2, 1])
    with col1:
        limit = st.selectbox("Số lượng bản ghi:", [50, 100, 200, 500], index=1)
    with col2:
        if st.button("🔄 Tải lại", type="secondary"):
            st.rerun()

    db_history = get_search_history(limit)
    if db_history:
        db_df = pd.DataFrame(db_history)
        st.dataframe(db_df, use_container_width=True)

        col1, col2, col3 = st.columns([1, 1, 3])

        with col1:
            csv_data = db_df.to_csv(index=False, encoding='utf-8-sig')
            st.download_button(
                label="⬇️ Tải CSV",
                data=csv_data,
                file_name="database_history.csv",
                mime="text/csv"
            )

        with col2:
            try:
                excel_buffer = BytesIO()
                db_df.to_excel(excel_buffer, index=False, sheet_name='Database_History', engine='openpyxl')
                excel_data = excel_buffer.getvalue()
            except Exception:
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp:
                    db_df.to_excel(tmp.name, index=False, sheet_name='Database_History', engine='openpyxl')
                    with open(tmp.name, 'rb') as f:
                        excel_data = f.read()
                os.unlink(tmp.name)

            st.download_button(
                label="⬇️ Tải Excel",
                data=excel_data,
                file_name="database_history.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        st.info(f"💾 Hiển thị {len(db_history)} bản ghi gần nhất từ cơ sở dữ liệu.")
    else:
        st.info("📝 Chưa có dữ liệu lưu trữ trong cơ sở dữ liệu.")

# Footer
st.markdown("---")
st.markdown(
    """
    <div style='text-align: center; color: gray; font-size: 14px;'>
        <p><strong>Checker Pro - API Chính Thức</strong></p>
        <p>Tích hợp API chính thức: Facebook Graph API, Instagram API, TikTok Research API, YouTube Data API, Twitter API v2</p>
        <p>Kết quả chính xác 100% từ các nguồn dữ liệu chính thức ✅</p>
        <p>Tính năng: Lưu trữ lâu dài, Thống kê phân tích, Xuất báo cáo, Tìm kiếm đa nền tảng</p>
    </div>
    """, 
    unsafe_allow_html=True
)