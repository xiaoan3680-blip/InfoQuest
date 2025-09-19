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

# Get Facebook access token from environment variables
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "YOUR_FACEBOOK_ACCESS_TOKEN")

@st.cache_data(ttl=300)  # Cache for 5 minutes
def safe_request(url, headers=None, max_retries=3, delay_range=(1, 3)):
    """
    Make a safe HTTP request with retry logic and rate limiting
    """
    if headers is None:
        headers = {}
    
    for attempt in range(max_retries):
        try:
            # Add random delay to avoid rate limiting
            if attempt > 0:
                delay = random.uniform(*delay_range)
                time.sleep(delay)
            
            response = session.get(url, headers=headers, timeout=15)
            
            if response.status_code == 200:
                return response
            elif response.status_code == 429:  # Too Many Requests
                time.sleep(5)  # Wait longer for rate limit
                continue
            elif response.status_code in [403, 404]:
                break  # Don't retry for these
            else:
                continue
                
        except requests.RequestException as e:
            if attempt == max_retries - 1:
                raise e
            continue
    
    return None

def get_fb_info(fb_id):
    """
    Retrieve Facebook user information using Graph API
    """
    url = f"https://graph.facebook.com/{fb_id}?fields=id,name,link,picture&access_token={ACCESS_TOKEN}"
    try:
        res = requests.get(url, timeout=10).json()
        if "error" in res:
            return {"Loại": "Facebook", "ID": fb_id, "Lỗi": res["error"]["message"]}
        return {
            "Loại": "Facebook",
            "ID": res.get("id"),
            "Tên": res.get("name"),
            "Link": res.get("link"),
            "Avatar": res.get("picture", {}).get("data", {}).get("url")
        }
    except Exception as e:
        return {"Loại": "Facebook", "ID": fb_id, "Lỗi": str(e)}

def check_phone(phone):
    """
    Generate search links for phone number across different platforms
    """
    return {
        "Loại": "Phone",
        "SĐT": phone,
        "Facebook Search": f"https://www.facebook.com/search/top?q={phone}",
        "Google Search": f"https://www.google.com/search?q={phone}",
        "Truecaller": f"https://www.truecaller.com/search/vn/{phone}"
    }

@st.cache_data(ttl=600)  # Cache for 10 minutes
def check_tiktok(username):
    """
    Check TikTok profile information with improved accuracy
    """
    clean_username = username.replace('@', '').strip()
    url = f"https://www.tiktok.com/@{clean_username}"
    
    try:
        response = safe_request(url)
        if response is None:
            return {"Loại": "TikTok", "Username": clean_username, "Lỗi": "Không thể kết nối tới TikTok"}
        
        html = response.text
        
        # Check if profile exists first
        if '"statusCode":404' in html or 'Không thể tìm thấy' in html or 'Page not found' in html:
            return {"Loại": "TikTok", "Username": clean_username, "Lỗi": "Profile không tồn tại"}
        
        # Initialize result
        result = {
            "Loại": "TikTok",
            "Username": clean_username,
            "Tên hiển thị": "Không xác định",
            "Link": url,
            "Avatar": "",
            "Status": "Tìm thấy profile"
        }
        
        # Multiple patterns for better accuracy
        patterns = {
            'nickname': [
                r'"nickname":"([^"]+)"',
                r'<title>([^|@]+)',
                r'"author":\{"id":"[^"]+","uniqueId":"[^"]+","nickname":"([^"]+)"',
                r'"uniqueId":"[^"]+","nickname":"([^"]+)"'
            ],
            'uniqueId': [
                r'"uniqueId":"([^"]+)"',
                r'/@([^/"?&]+)',
                r'"author":\{"id":"[^"]+","uniqueId":"([^"]+)"'
            ],
            'avatar': [
                r'"avatarLarger":"([^"]+)"',
                r'"avatarMedium":"([^"]+)"',
                r'"avatarThumb":"([^"]+)"',
                r'"avatar":"([^"]+)"'
            ]
        }
        
        # Try multiple patterns for each field
        found_data = False
        for field, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, html, re.IGNORECASE)
                if match:
                    value = match.group(1).strip()
                    if value and value != "":
                        found_data = True
                        if field == 'nickname':
                            # Clean up the nickname
                            clean_name = value.replace('\\u', '').replace(' | TikTok', '').strip()
                            if clean_name and len(clean_name) > 0:
                                result["Tên hiển thị"] = clean_name
                        elif field == 'uniqueId':
                            if value != clean_username:
                                result["Username"] = value
                        elif field == 'avatar':
                            clean_avatar = value.replace("\\u0026", "&").replace("\\", "")
                            if clean_avatar.startswith('http'):
                                result["Avatar"] = clean_avatar
                    break
        
        # If we found some data, consider it successful
        if found_data or ('tiktok' in html.lower() and clean_username.lower() in html.lower()):
            return result
        else:
            return {"Loại": "TikTok", "Username": clean_username, "Lỗi": "Không thể lấy thông tin profile"}
        
    except Exception as e:
        return {"Loại": "TikTok", "Username": clean_username, "Lỗi": f"Lỗi kết nối: {str(e)}"}

@st.cache_data(ttl=600)  # Cache for 10 minutes
def check_instagram(username):
    """
    Check Instagram profile information with improved accuracy
    """
    url = f"https://www.instagram.com/{username}/"
    
    # Try different user agents for better success rate
    user_agents = [
        "Mozilla/5.0 (iPhone; CPU iPhone OS 14_7_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.2 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Android 10; Mobile; rv:81.0) Gecko/81.0 Firefox/81.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ]
    
    for user_agent in user_agents:
        try:
            headers = {'User-Agent': user_agent}
            response = safe_request(url, headers=headers)
            
            if response is None:
                continue
                
            html = response.text
            
            # Multiple extraction patterns for better accuracy
            patterns = {
                'full_name': [
                    r'"full_name":"([^"]+)"',
                    r'<meta property="og:title" content="([^"]+)"',
                    r'"title":"([^"]+)"'
                ],
                'avatar': [
                    r'"profile_pic_url":"([^"]+)"',
                    r'"profile_pic_url_hd":"([^"]+)"',
                    r'<meta property="og:image" content="([^"]+)"'
                ],
                'is_private': [
                    r'"is_private":(true|false)',
                    r'"isPrivate":(true|false)'
                ]
            }
            
            result = {
                "Loại": "Instagram",
                "Username": username,
                "Tên hiển thị": "Không xác định",
                "Link": url,
                "Avatar": "",
                "Riêng tư": "Không xác định"
            }
            
            # Check if profile exists
            if '"GraphUser"' in html or '"is_private"' in html or username.lower() in html.lower():
                # Extract information using multiple patterns
                for field, pattern_list in patterns.items():
                    for pattern in pattern_list:
                        match = re.search(pattern, html)
                        if match:
                            value = match.group(1)
                            if field == 'full_name':
                                result["Tên hiển thị"] = value.replace('\\u', '').strip()
                            elif field == 'avatar':
                                result["Avatar"] = value.replace("\\u0026", "&")
                            elif field == 'is_private':
                                result["Riêng tư"] = "Có" if value == 'true' else "Không"
                            break
                
                return result
            else:
                # Try next user agent
                continue
                
        except Exception:
            continue
    
    return {"Loại": "Instagram", "Username": username, "Lỗi": "Không thể truy cập hoặc profile không tồn tại"}

@st.cache_data(ttl=600)  # Cache for 10 minutes
def check_youtube(channel_input):
    """
    Check YouTube channel information with improved accuracy
    """
    # Handle different YouTube URL formats
    channel_name = channel_input
    url = f"https://www.youtube.com/@{channel_input}"
    
    if "youtube.com" in channel_input:
        url = channel_input
        if "/c/" in channel_input:
            channel_name = channel_input.split("/c/")[-1]
        elif "/channel/" in channel_input:
            channel_name = channel_input.split("/channel/")[-1]
        elif "/@" in channel_input:
            channel_name = channel_input.split("/@")[-1]
        elif "/user/" in channel_input:
            channel_name = channel_input.split("/user/")[-1]
    
    # Try multiple URL formats
    urls_to_try = [
        f"https://www.youtube.com/@{channel_name}",
        f"https://www.youtube.com/c/{channel_name}",
        f"https://www.youtube.com/user/{channel_name}",
        url if "youtube.com" in url else f"https://www.youtube.com/@{channel_name}"
    ]
    
    for attempt_url in urls_to_try:
        try:
            response = safe_request(attempt_url)
            if response is None:
                continue
                
            html = response.text
            
            # Multiple patterns for better extraction
            patterns = {
                'title': [
                    r'"title":"([^"]+)"',
                    r'<meta name="title" content="([^"]+)"',
                    r'<title>([^|]+)',
                    r'"channelMetadataRenderer":\{"title":"([^"]+)"'
                ],
                'subscribers': [
                    r'"subscriberCountText":\{"simpleText":"([^"]+)"',
                    r'"subscriberCountText":\{"runs":\[\{"text":"([^"]+)"',
                    r'"subscribers":{"simpleText":"([^"]+)"'
                ],
                'avatar': [
                    r'"avatar":\{"thumbnails":\[\{"url":"([^"]+)"',
                    r'"channelThumbnailWithLinkRenderer":\{"thumbnail":\{"thumbnails":\[\{"url":"([^"]+)"',
                    r'<link rel="image_src" href="([^"]+)"'
                ]
            }
            
            # Check if this is a valid channel page
            if ('"@' + channel_name in html or 
                'ytInitialData' in html or 
                'channelMetadataRenderer' in html or
                'c4TabbedHeaderRenderer' in html):
                
                result = {
                    "Loại": "YouTube",
                    "Channel": channel_name,
                    "Tên kênh": "Không xác định",
                    "Link": attempt_url,
                    "Avatar": "",
                    "Subscribers": "Không xác định"
                }
                
                # Extract information using multiple patterns
                for field, pattern_list in patterns.items():
                    for pattern in pattern_list:
                        match = re.search(pattern, html)
                        if match:
                            value = match.group(1)
                            if field == 'title':
                                result["Tên kênh"] = value.replace('\\u', '').strip()
                                if ' - YouTube' in result["Tên kênh"]:
                                    result["Tên kênh"] = result["Tên kênh"].replace(' - YouTube', '')
                            elif field == 'subscribers':
                                result["Subscribers"] = value
                            elif field == 'avatar':
                                result["Avatar"] = value
                            break
                
                # Validate we found meaningful data
                if result["Tên kênh"] != "Không xác định" or result["Subscribers"] != "Không xác định":
                    return result
                
        except Exception:
            continue
    
    return {"Loại": "YouTube", "Channel": channel_name, "Lỗi": "Không thể tìm thấy kênh hoặc kết nối thất bại"}

def universal_search(query):
    """
    Perform universal search across multiple platforms
    """
    results = []
    
    # Detect query type
    is_email = "@" in query and "." in query and not query.startswith("@")
    is_phone = query.replace("+", "").replace("-", "").replace(" ", "").isdigit()
    is_username = not is_email and not is_phone
    
    if is_email:
        # Email search across platforms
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
        
        # Add username search on social platforms for the email username part
        results.append({
            "Platform": "Social Media",
            "Query": username_part,
            "Instagram": f"https://www.instagram.com/{username_part}/",
            "TikTok": f"https://www.tiktok.com/@{username_part}",
            "YouTube": f"https://www.youtube.com/@{username_part}",
            "Twitter": f"https://twitter.com/{username_part}"
        })
    
    elif is_phone:
        # Phone number search
        results.append({
            "Platform": "Phone Search",
            "Query": query,
            "Type": "Phone",
            "Facebook Search": f"https://www.facebook.com/search/top?q={query}",
            "Google Search": f"https://www.google.com/search?q={query}",
            "Truecaller": f"https://www.truecaller.com/search/vn/{query}",
            "WhatsApp": f"https://wa.me/{query.replace('+', '').replace('-', '').replace(' ', '')}"
        })
    
    else:
        # Username search across platforms
        clean_username = query.replace("@", "")
        results.append({
            "Platform": "Social Media",
            "Query": clean_username,
            "Type": "Username",
            "Facebook": f"https://www.facebook.com/{clean_username}",
            "Instagram": f"https://www.instagram.com/{clean_username}/",
            "TikTok": f"https://www.tiktok.com/@{clean_username}",
            "YouTube": f"https://www.youtube.com/@{clean_username}",
            "Twitter": f"https://twitter.com/{clean_username}",
            "LinkedIn": f"https://www.linkedin.com/in/{clean_username}",
            "GitHub": f"https://github.com/{clean_username}"
        })
        
        # Add Google search
        results.append({
            "Platform": "Search Engines",
            "Query": clean_username,
            "Google": f"https://www.google.com/search?q=\"{clean_username}\"",
            "Bing": f"https://www.bing.com/search?q={clean_username}",
            "DuckDuckGo": f"https://duckduckgo.com/?q={clean_username}"
        })
    
    return results

def copy_to_clipboard_js(text):
    """
    Generate JavaScript code to copy text to clipboard
    """
    return f"""
    <script>
    function copyToClipboard(text) {{
        navigator.clipboard.writeText(text).then(function() {{
            console.log('Copied to clipboard successfully!');
        }}, function(err) {{
            console.error('Could not copy text: ', err);
        }});
    }}
    </script>
    """

# Configure Streamlit page
st.set_page_config(
    page_title="Checker Pro", 
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Main title
st.title("📊 Checker Pro (Facebook + Phone + TikTok)")
st.markdown("---")

# Initialize session state for history
if "history" not in st.session_state:
    st.session_state.history = []

# Create tabs for different search types  
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["🔵 Facebook ID", "📱 Số điện thoại", "🎵 TikTok Username", "📷 Instagram", "🎬 YouTube", "🔍 Tìm kiếm tổng hợp", "📊 Thống kê"])

# Facebook ID Tab
with tab1:
    st.header("🔵 Tra cứu Facebook ID")
    fb_id = st.text_input("Nhập Facebook ID:", key="fb_id_input")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Check Facebook", type="primary"):
            if fb_id:
                with st.spinner("Đang tra cứu Facebook..."):
                    data = get_fb_info(fb_id)
                    st.session_state.history.append(data)
                    # Save to database
                    save_search_result("Facebook", fb_id, data)
                    
                if "Lỗi" in data:
                    st.error(f"❌ {data['Lỗi']}")
                else:
                    st.success("✅ Tìm thấy thông tin!")
                    
                    # Display Facebook profile information
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        if data.get('Avatar'):
                            try:
                                st.image(data['Avatar'], width=150)
                            except Exception:
                                st.markdown("🖼️ *Avatar không thể hiển thị*")
                                st.markdown(f"[Xem avatar]({data['Avatar']})")
                    
                    with col_info:
                        st.markdown(f"**Tên:** {data.get('Tên', 'N/A')}")
                        st.markdown(f"**ID:** {data.get('ID', 'N/A')}")
                        if data.get('Link'):
                            st.markdown(f"**Profile:** [🔗 Xem Profile]({data['Link']})")
                        
                        # Copy button
                        if st.button("📋 Copy ID", key="copy_fb_id"):
                            st.code(data.get('ID', ''), language=None)
                            st.info("✅ ID đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập Facebook ID!")

# Phone Number Tab
with tab2:
    st.header("📱 Tra cứu số điện thoại")
    phone = st.text_input("Nhập số điện thoại:", key="phone_input")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Check Phone", type="primary"):
            if phone:
                data = check_phone(phone)
                st.session_state.history.append(data)
                # Save to database
                save_search_result("Phone", phone, data)
                
                st.success("✅ Đã tạo link tìm kiếm!")
                
                # Display search links
                st.markdown(f"**Số điện thoại:** {data['SĐT']}")
                st.markdown("**Tìm kiếm trên các nền tảng:**")
                
                col_fb, col_gg, col_tc = st.columns(3)
                with col_fb:
                    st.markdown(f"[🔵 Facebook]({data['Facebook Search']})")
                with col_gg:
                    st.markdown(f"[🔍 Google]({data['Google Search']})")
                with col_tc:
                    st.markdown(f"[📞 Truecaller]({data['Truecaller']})")
                
                # Copy button
                if st.button("📋 Copy Phone", key="copy_phone"):
                    st.code(phone, language=None)
                    st.info("✅ Số điện thoại đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập số điện thoại!")

# TikTok Tab
with tab3:
    st.header("🎵 Tra cứu TikTok Username")
    username = st.text_input("Nhập TikTok username (không có @):", key="tiktok_input")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Check TikTok", type="primary"):
            if username:
                with st.spinner("Đang tra cứu TikTok..."):
                    data = check_tiktok(username)
                    st.session_state.history.append(data)
                    # Save to database
                    save_search_result("TikTok", username, data)
                
                if "Lỗi" in data:
                    st.error(f"❌ {data['Lỗi']}")
                    # Show debug info for TikTok issues
                    with st.expander("🔍 Thông tin debug"):
                        st.write("Dữ liệu trả về:")
                        st.json(data)
                else:
                    st.success("✅ Tìm thấy thông tin!")
                    
                    # Display TikTok profile information
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        if data.get('Avatar'):
                            try:
                                st.image(data['Avatar'], width=150)
                            except Exception:
                                st.markdown("🖼️ *Avatar không thể hiển thị*")
                                if data.get('Avatar'):
                                    st.markdown(f"[Xem avatar]({data['Avatar']})")
                    
                    with col_info:
                        # Display all available information
                        display_name = data.get('Tên hiển thị', 'Không xác định')
                        username_display = data.get('Username', username)
                        
                        st.markdown(f"**Tên hiển thị:** {display_name}")
                        st.markdown(f"**Username:** @{username_display}")
                        
                        if data.get('Link'):
                            st.markdown(f"**Profile:** [🔗 Xem Profile]({data['Link']})")
                        
                        # Show raw data for debugging
                        with st.expander("📊 Dữ liệu chi tiết"):
                            for key, value in data.items():
                                if key not in ['Loại']:
                                    st.write(f"**{key}:** {value}")
                        
                        # Copy button
                        if st.button("📋 Copy Username", key="copy_tiktok"):
                            st.code(f"@{username_display}", language=None)
                            st.info("✅ Username đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập TikTok username!")

# Instagram Tab
with tab4:
    st.header("📷 Tra cứu Instagram Username")
    instagram_username = st.text_input("Nhập Instagram username (không có @):", key="instagram_input")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Check Instagram", type="primary"):
            if instagram_username:
                with st.spinner("Đang tra cứu Instagram..."):
                    data = check_instagram(instagram_username)
                    st.session_state.history.append(data)
                    # Save to database
                    save_search_result("Instagram", instagram_username, data)
                
                if "Lỗi" in data:
                    st.error(f"❌ {data['Lỗi']}")
                else:
                    st.success("✅ Tìm thấy thông tin!")
                    
                    # Display Instagram profile information
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        if data.get('Avatar'):
                            try:
                                st.image(data['Avatar'], width=150)
                            except Exception:
                                st.markdown("🖼️ *Avatar không thể hiển thị*")
                                st.markdown(f"[Xem avatar]({data['Avatar']})")
                    
                    with col_info:
                        st.markdown(f"**Tên hiển thị:** {data.get('Tên hiển thị', 'N/A')}")
                        st.markdown(f"**Username:** @{data.get('Username', 'N/A')}")
                        st.markdown(f"**Riêng tư:** {data.get('Riêng tư', 'N/A')}")
                        if data.get('Link'):
                            st.markdown(f"**Profile:** [🔗 Xem Profile]({data['Link']})")
                        
                        # Copy button
                        if st.button("📋 Copy Username", key="copy_instagram"):
                            st.code(f"@{instagram_username}", language=None)
                            st.info("✅ Username đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập Instagram username!")

# YouTube Tab
with tab5:
    st.header("🎬 Tra cứu YouTube Channel")
    youtube_channel = st.text_input("Nhập YouTube channel name hoặc URL:", key="youtube_input")
    st.caption("Ví dụ: @channelname hoặc https://www.youtube.com/@channelname")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Check YouTube", type="primary"):
            if youtube_channel:
                with st.spinner("Đang tra cứu YouTube..."):
                    data = check_youtube(youtube_channel)
                    st.session_state.history.append(data)
                    # Save to database
                    save_search_result("YouTube", youtube_channel, data)
                
                if "Lỗi" in data:
                    st.error(f"❌ {data['Lỗi']}")
                else:
                    st.success("✅ Tìm thấy thông tin!")
                    
                    # Display YouTube channel information
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        if data.get('Avatar'):
                            try:
                                st.image(data['Avatar'], width=150)
                            except Exception:
                                st.markdown("🖼️ *Avatar không thể hiển thị*")
                                st.markdown(f"[Xem avatar]({data['Avatar']})")
                    
                    with col_info:
                        st.markdown(f"**Tên kênh:** {data.get('Tên kênh', 'N/A')}")
                        st.markdown(f"**Channel:** {data.get('Channel', 'N/A')}")
                        st.markdown(f"**Subscribers:** {data.get('Subscribers', 'N/A')}")
                        if data.get('Link'):
                            st.markdown(f"**Channel:** [🔗 Xem Channel]({data['Link']})")
                        
                        # Copy button
                        if st.button("📋 Copy Channel", key="copy_youtube"):
                            st.code(data.get('Link', youtube_channel), language=None)
                            st.info("✅ Link channel đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập YouTube channel!")

# Universal Search Tab
with tab6:
    st.header("🔍 Tìm kiếm tổng hợp")
    st.markdown("Tìm kiếm thông tin trên nhiều nền tảng cùng lúc với email, username hoặc số điện thoại")
    
    universal_query = st.text_input("Nhập email, username hoặc số điện thoại:", key="universal_input")
    st.caption("Ví dụ: user@gmail.com, @username, hoặc +84912345678")
    
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("Tìm kiếm tổng hợp", type="primary"):
            if universal_query:
                with st.spinner("Đang tìm kiếm trên nhiều nền tảng..."):
                    results = universal_search(universal_query)
                    
                    # Save to database and session
                    search_data = {"Loại": "Universal", "Query": universal_query, "Results": len(results)}
                    st.session_state.history.append(search_data)
                    save_search_result("Universal", universal_query, search_data)
                
                st.success(f"✅ Tìm thấy {len(results)} nhóm kết quả!")
                
                # Display results
                for i, result in enumerate(results):
                    with st.expander(f"📋 {result['Platform']} - {result.get('Type', 'Search')}", expanded=(i==0)):
                        st.write(f"**Truy vấn:** {result['Query']}")
                        
                        # Display links in columns
                        links = {k: v for k, v in result.items() if k not in ['Platform', 'Query', 'Type'] and isinstance(v, str) and v.startswith('http')}
                        
                        if links:
                            # Create columns for links
                            cols = st.columns(min(3, len(links)))
                            for idx, (platform, url) in enumerate(links.items()):
                                with cols[idx % 3]:
                                    st.markdown(f"[🔗 {platform}]({url})")
                        
                        # Display additional info
                        info = {k: v for k, v in result.items() if k not in ['Platform', 'Query', 'Type'] and not (isinstance(v, str) and v.startswith('http'))}
                        if info:
                            for key, value in info.items():
                                st.write(f"**{key}:** {value}")
                
                # Copy button for query
                if st.button("📋 Copy Query", key="copy_universal"):
                    st.code(universal_query, language=None)
                    st.info("✅ Truy vấn đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập thông tin tìm kiếm!")

# Analytics Tab
with tab7:
    st.header("📊 Thống kê & Phân tích")
    
    # Display search statistics
    try:
        stats_data = get_search_stats()
        if stats_data and len(stats_data) > 0:
            st.subheader("📈 Thống kê tổng quan")
            stats_df = pd.DataFrame(stats_data)
            st.dataframe(stats_df, use_container_width=True)
            
            # Create charts
            col1, col2 = st.columns(2)
            with col1:
                # Bar chart for search types
                if not stats_df.empty and len(stats_df) > 0:
                    st.subheader("📊 Phân bố loại tìm kiếm")
                    try:
                        fig_data = stats_df.set_index('Loại tìm kiếm')['Tổng số']
                        if not fig_data.empty:
                            st.bar_chart(fig_data)
                    except Exception as chart_error:
                        st.write("Không thể hiển thị biểu đồ phân bố")
                        st.write(f"Debug: {chart_error}")
            
            with col2:
                # Success rate chart
                if not stats_df.empty and len(stats_df) > 0:
                    st.subheader("✅ Tỷ lệ thành công")
                    try:
                        success_data = stats_df.set_index('Loại tìm kiếm')[['Thành công', 'Thất bại']]
                        if not success_data.empty:
                            st.bar_chart(success_data)
                    except Exception as chart_error:
                        st.write("Không thể hiển thị biểu đồ tỷ lệ")
                        st.write(f"Debug: {chart_error}")
        else:
            st.info("📝 Chưa có dữ liệu thống kê. Hãy thực hiện một vài tìm kiếm!")
    except Exception as e:
        st.error(f"Lỗi khi tải thống kê: {str(e)}")
    
    # Display search trends
    st.subheader("📅 Xu hướng tìm kiếm 7 ngày qua")
    trends_data = get_search_trends(7)
    if trends_data:
        trends_df = pd.DataFrame(trends_data)
        if not trends_df.empty:
            # Pivot table for better visualization
            pivot_df = trends_df.pivot_table(index='Ngày', columns='Loại', values='Số lượng', fill_value=0)
            st.line_chart(pivot_df)
            
            # Show raw data
            with st.expander("Xem dữ liệu chi tiết"):
                st.dataframe(trends_df, width='stretch')
    else:
        st.info("📝 Chưa có dữ liệu xu hướng. Hãy thực hiện một vài tìm kiếm!")
        
    # Database statistics
    st.subheader("💾 Thông tin cơ sở dữ liệu")
    db_history = get_search_history(10)
    if db_history:
        st.write(f"**Tổng số bản ghi:** {len(get_search_history(1000))}")
        st.write(f"**10 tìm kiếm gần nhất:**")
        recent_df = pd.DataFrame(db_history)
        st.dataframe(recent_df, width='stretch')
    else:
        st.info("📝 Chưa có dữ liệu trong cơ sở dữ liệu.")

# History Section
st.markdown("---")
st.header("📋 Lịch sử tra cứu")

# Choice between session history and database history
history_type = st.radio(
    "Chọn loại lịch sử:",
    ["📱 Phiên hiện tại", "💾 Lưu trữ lâu dài"],
    horizontal=True
)

if history_type == "📱 Phiên hiện tại":
    # Session history (current session only)
    if st.session_state.history:
        st.write("**Lịch sử phiên làm việc hiện tại:**")
        df = pd.DataFrame(st.session_state.history)
        st.dataframe(df, width='stretch')
        
        # Export options for session history
        col1, col2, col3 = st.columns([1, 1, 3])
        
        with col1:
            # CSV download
            csv_data = df.to_csv(index=False, encoding='utf-8-sig')
            st.download_button(
                label="⬇️ Tải CSV",
                data=csv_data,
                file_name="session_history.csv",
                mime="text/csv"
            )
        
        with col2:
            # Excel download
            try:
                excel_buffer = BytesIO()
                df.to_excel(excel_buffer, index=False, sheet_name='Session_History', engine='openpyxl')  # type: ignore
                excel_data = excel_buffer.getvalue()
            except Exception:
                # Fallback: create a temporary file for Excel export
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
        
        # Clear session history button
        if st.button("🗑️ Xóa lịch sử phiên", type="secondary"):
            st.session_state.history = []
            st.rerun()
    else:
        st.info("📝 Chưa có lịch sử tra cứu nào trong phiên hiện tại.")

else:
    # Database history (persistent)
    st.write("**Lịch sử lưu trữ lâu dài:**")
    
    # Controls for database history
    col1, col2 = st.columns([2, 1])
    with col1:
        limit = st.selectbox("Số lượng bản ghi hiển thị:", [50, 100, 200, 500], index=1)
    with col2:
        if st.button("🔄 Tải lại", type="secondary"):
            st.rerun()
    
    # Get and display database history
    db_history = get_search_history(limit)
    if db_history:
        db_df = pd.DataFrame(db_history)
        st.dataframe(db_df, width='stretch')
        
        # Export options for database history
        col1, col2, col3 = st.columns([1, 1, 3])
        
        with col1:
            # CSV download
            csv_data = db_df.to_csv(index=False, encoding='utf-8-sig')
            st.download_button(
                label="⬇️ Tải CSV",
                data=csv_data,
                file_name="database_history.csv",
                mime="text/csv"
            )
        
        with col2:
            # Excel download
            try:
                excel_buffer = BytesIO()
                db_df.to_excel(excel_buffer, index=False, sheet_name='Database_History', engine='openpyxl')  # type: ignore
                excel_data = excel_buffer.getvalue()
            except Exception:
                # Fallback: create a temporary file for Excel export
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
        <p>Checker Pro - Nền tảng tìm kiếm thông tin social media</p>
        <p>Hỗ trợ: Facebook ID, Số điện thoại, TikTok, Instagram, YouTube, Tìm kiếm tổng hợp</p>
        <p>Tính năng: Lưu trữ lâu dài, Thống kê phân tích, Xuất báo cáo</p>
    </div>
    """, 
    unsafe_allow_html=True
)
