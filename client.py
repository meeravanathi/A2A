import asyncio
import uuid
import httpx
import streamlit as st
from datetime import datetime

AGENT_URL = "http://localhost:9000/"

st.set_page_config(
    page_title="AI Travel Planner",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        text-align: center;
        background: linear-gradient(120deg, #1e3a8a 0%, #3b82f6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        padding: 1rem 0;
    }
    .agent-status {
        padding: 0.5rem 1rem;
        border-radius: 10px;
        margin: 0.5rem 0;
        font-weight: 500;
    }
    .agent-active {
        background-color: #d1fae5;
        color: #065f46;
    }
    .chat-message {
        padding: 1rem;
        border-radius: 10px;
        margin: 1rem 0;
        border-left: 4px solid;
    }
    .user-message {
        background-color: #eff6ff;
        border-color: #3b82f6;
    }
    .agent-message {
        background-color: #f0fdf4;
        border-color: #10b981;
        color: black;
    }
    .thinking {
        background-color: #fef3c7;
        border-color: #f59e0b;
    }
    .stButton>button {
        width: 100%;
        background: linear-gradient(120deg, #3b82f6 0%, #1e40af 100%);
        color: white;
        border: none;
        padding: 0.75rem;
        font-size: 1.1rem;
        font-weight: 600;
        border-radius: 10px;
    }
    .stButton>button:hover {
        background: linear-gradient(120deg, #2563eb 0%, #1e3a8a 100%);
    }
    .example-box {
        background-color: #f8fafc;
        padding: 1rem;
        border-radius: 8px;
        border: 1px solid #e2e8f0;
        margin: 0.5rem 0;
    }
</style>
""", unsafe_allow_html=True)

if 'messages' not in st.session_state:
    st.session_state.messages = []
if 'processing' not in st.session_state:
    st.session_state.processing = False

st.markdown('<h1 class="main-header"> AI Travel Planner ✈️</h1>', unsafe_allow_html=True)


with st.sidebar:
    st.markdown("###  Agent Status")
    
    col1, col2 = st.columns([1, 3])
    with col1:
        st.markdown("")
    with col2:
        st.markdown('<div class="agent-status agent-active">Coordinator Agent</div>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([1, 3])
    with col1:
        st.markdown("")
    with col2:
        st.markdown('<div class="agent-status agent-active">Flight Agent</div>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([1, 3])
    with col1:
        st.markdown("")
    with col2:
        st.markdown('<div class="agent-status agent-active">Hotel Agent</div>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([1, 3])
    with col1:
        st.markdown("")
    with col2:
        st.markdown('<div class="agent-status agent-active">Activity Agent</div>', unsafe_allow_html=True)
    
    st.markdown("---")
    st.markdown("### 📊 System Info")
    st.info(f"**Coordinator:** `localhost:9000`\n\n**Agents:** 3 specialist agents\n\n**Status:** 🟢 Online")
    
    st.markdown("---")
    st.markdown("### 💡 Quick Tips")
    st.markdown("""
    - Be specific about dates
    - Mention your budget
    - Include preferences
    - Specify group size
    """)
    
    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()

col1, col2 = st.columns([2, 1])

with col1:
    st.markdown("###  Chat with AI Travel Planner")



st.markdown("---")

examples_container = st.expander(" Example Requests", expanded=False)
with examples_container:
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("🗼 Paris Trip"):
            st.session_state.example_text = "Plan a 5-day trip to Paris in March with a budget of $3000. I love art, history, and French cuisine."
            st.rerun()
        
        if st.button("🏖️ Bali Vacation"):
            st.session_state.example_text = "Family vacation to Bali for 7 days in July. Budget $5000. Looking for beach activities and cultural experiences."
            st.rerun()
    
    with col2:
        if st.button("🗾 Tokyo Adventure"):
            st.session_state.example_text = "Solo trip to Tokyo for 6 days in April. Budget $2500. Interested in technology, anime, and traditional temples."
            st.rerun()
        
        if st.button("🏰 London Weekend"):
            st.session_state.example_text = "Weekend getaway to London from New York. Budget $1500. Want to see museums and try local pubs."
            st.rerun()

for message in st.session_state.messages:
    if message["role"] == "user":
        st.markdown(f"""
        <div class="chat-message user-message">
            <strong>👤 You:</strong><br>
            {message["content"]}
        </div>
        """, unsafe_allow_html=True)
    elif message["role"] == "thinking":
        st.markdown(f"""
        <div class="chat-message thinking">
            <strong>🤔 AI Agents Working:</strong><br>
            {message["content"]}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="chat-message agent-message">
            <strong>🤖 Travel Planner:</strong><br>
            {message["content"]}
        </div>
        """, unsafe_allow_html=True)

async def send_request(user_text):
    payload = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "message_id": uuid.uuid4().hex,
                "parts": [
                    {
                        "type": "text",
                        "text": user_text
                    }
                ],
            }
        },
    }

    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(AGENT_URL, json=payload)
        response.raise_for_status()
        data = response.json()

        if "error" in data:
            return f"❌ Error: {data['error'].get('message', 'Unknown error')}"

        result = data.get("result", {})
        
        if "parts" in result:
            for part in result["parts"]:
                if part.get("kind") == "text" or part.get("type") == "text":
                    return part["text"]
        
        return "No response received from agents."

user_input = st.text_area(
    "What's your travel plan? 🗺️",
    height=100,
    placeholder="Example: I want to plan a 4-day trip to Paris in January with a budget of $3000. I'm interested in art, history, and good food.",
    value=st.session_state.get('example_text', ''),
    key="user_input"
)

if 'example_text' in st.session_state:
    del st.session_state.example_text

col1, col2, col3 = st.columns([1, 2, 1])

with col2:
    submit_button = st.button("✈️ Plan My Trip", disabled=st.session_state.processing, use_container_width=True)

if submit_button and user_input and not st.session_state.processing:
    st.session_state.processing = True
    
    st.session_state.messages.append({
        "role": "user",
        "content": user_input
    })
    
    st.session_state.messages.append({
        "role": "thinking",
        "content": "🔄 Coordinator is analyzing your request...<br>✈️ Consulting Flight Agent...<br>🏨 Consulting Hotel Agent...<br>🎭 Consulting Activity Agent..."
    })
    
    st.rerun()

if st.session_state.processing:
    with st.spinner("🤖 AI Agents are planning your trip..."):
        try:
            last_user_message = None
            for msg in reversed(st.session_state.messages):
                if msg["role"] == "user":
                    last_user_message = msg["content"]
                    break
            
            if last_user_message:
                response = asyncio.run(send_request(last_user_message))
                
                if st.session_state.messages and st.session_state.messages[-1]["role"] == "thinking":
                    st.session_state.messages.pop()
                
                st.session_state.messages.append({
                    "role": "agent",
                    "content": response
                })
        except Exception as e:
            st.session_state.messages.append({
                "role": "agent",
                "content": f"❌ An error occurred: {str(e)}"
            })
        finally:
            st.session_state.processing = False
            st.rerun()

st.markdown("---")
st.markdown("""

""", unsafe_allow_html=True)