import streamlit as st
import requests
import pandas as pd
import re
import os
import json
from io import BytesIO
from database import save_search_result, get_search_history, get_search_stats, get_search_trends

# Get Facebook access token from environment variables
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "YOUR_FACEBOOK_ACCESS_TOKEN")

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

def check_tiktok(username):
    """
    Check TikTok profile information by scraping the profile page
    """
    url = f"https://www.tiktok.com/@{username}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            html = res.text
            # Extract nickname from the HTML
            match_name = re.search(r'"nickname":"(.*?)"', html)
            nickname = match_name.group(1) if match_name else "Không tìm thấy"
            
            # Extract avatar URL
            match_avatar = re.search(r'"avatarLarger":"(.*?)"', html)
            avatar = match_avatar.group(1).replace("\\u0026", "&") if match_avatar else ""
            
            # Extract unique ID
            match_id = re.search(r'"uniqueId":"(.*?)"', html)
            unique_id = match_id.group(1) if match_id else username
            
            return {
                "Loại": "TikTok",
                "Username": unique_id,
                "Tên hiển thị": nickname,
                "Link": url,
                "Avatar": avatar
            }
        else:
            return {"Loại": "TikTok", "Username": username, "Lỗi": f"Status {res.status_code}"}
    except Exception as e:
        return {"Loại": "TikTok", "Username": username, "Lỗi": str(e)}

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
tab1, tab2, tab3, tab4 = st.tabs(["🔵 Facebook ID", "📱 Số điện thoại", "🎵 TikTok Username", "📊 Thống kê"])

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
                            st.image(data['Avatar'], width=150)
                    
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
                else:
                    st.success("✅ Tìm thấy thông tin!")
                    
                    # Display TikTok profile information
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        if data.get('Avatar'):
                            st.image(data['Avatar'], width=150)
                    
                    with col_info:
                        st.markdown(f"**Tên hiển thị:** {data.get('Tên hiển thị', 'N/A')}")
                        st.markdown(f"**Username:** @{data.get('Username', 'N/A')}")
                        if data.get('Link'):
                            st.markdown(f"**Profile:** [🔗 Xem Profile]({data['Link']})")
                        
                        # Copy button
                        if st.button("📋 Copy Username", key="copy_tiktok"):
                            st.code(f"@{username}", language=None)
                            st.info("✅ Username đã được hiển thị để copy!")
            else:
                st.warning("⚠️ Vui lòng nhập TikTok username!")

# Analytics Tab
with tab4:
    st.header("📊 Thống kê & Phân tích")
    
    # Display search statistics
    stats_data = get_search_stats()
    if stats_data:
        st.subheader("📈 Thống kê tổng quan")
        stats_df = pd.DataFrame(stats_data)
        st.dataframe(stats_df, use_container_width=True)
        
        # Create charts
        col1, col2 = st.columns(2)
        with col1:
            # Pie chart for search types
            if not stats_df.empty:
                st.subheader("🥧 Phân bố loại tìm kiếm")
                fig_data = stats_df.set_index('Loại tìm kiếm')['Tổng số']
                st.bar_chart(fig_data)
        
        with col2:
            # Success rate chart
            if not stats_df.empty:
                st.subheader("✅ Tỷ lệ thành công")
                success_data = stats_df.set_index('Loại tìm kiếm')[['Thành công', 'Thất bại']]
                st.bar_chart(success_data)
    
    # Display search trends
    st.subheader("📅 xu hướng tìm kiếm 7 ngày qua")
    trends_data = get_search_trends(7)
    if trends_data:
        trends_df = pd.DataFrame(trends_data)
        if not trends_df.empty:
            # Pivot table for better visualization
            pivot_df = trends_df.pivot_table(index='Ngày', columns='Loại', values='Số lượng', fill_value=0)
            st.line_chart(pivot_df)
            
            # Show raw data
            with st.expander("Xem dữ liệu chi tiết"):
                st.dataframe(trends_df, use_container_width=True)
    else:
        st.info("📝 Chưa có dữ liệu xu hướng. Hãy thực hiện một vài tìm kiếm!")
        
    # Database statistics
    st.subheader("💾 Thông tin cơ sở dữ liệu")
    db_history = get_search_history(10)
    if db_history:
        st.write(f"**Tổng số bản ghi:** {len(get_search_history(1000))}")
        st.write(f"**10 tìm kiếm gần nhất:**")
        recent_df = pd.DataFrame(db_history)
        st.dataframe(recent_df, use_container_width=True)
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
        st.dataframe(df, use_container_width=True)
        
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
        st.dataframe(db_df, use_container_width=True)
        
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
        <p>Checker Pro - Công cụ tra cứu thông tin social media</p>
        <p>Hỗ trợ: Facebook ID, Số điện thoại, TikTok Username</p>
    </div>
    """, 
    unsafe_allow_html=True
)
