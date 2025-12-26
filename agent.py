import asyncio
import uuid
import os
from typing import Dict

import httpx
import uvicorn
from groq import AsyncGroq

from a2a.server.agent_execution import AgentExecutor
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCard,
    AgentSkill,
    AgentCapabilities,
    Message,
    TextPart,
)
from a2a.utils import new_agent_text_message

def extract_text(message: Message) -> str:
    for part in message.parts:
        if isinstance(part, TextPart):
            return part.text
    return ""

class GroqAgentBase(AgentExecutor):
    def __init__(self, groq_client: AsyncGroq):
        self.groq_client = groq_client

    async def cancel(self):
        return

    async def call_llm(self, system_prompt, user_prompt, max_tokens=600):
        resp = await self.groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content.strip()

class FlightAgentExecutor(GroqAgentBase):
    async def execute(self, context, event_queue):
        q = extract_text(context.message)
        print(f"[FlightAgent] Processing request...")
        reply = await self.call_llm(
            "You are a flight booking expert. Provide realistic and specific flight suggestions based on the user's request.",
            f"""Based on this travel request, suggest 2-3 realistic flight options:
{q}

IMPORTANT: Only suggest flights if:
1. The request mentions a clear origin and destination
2. The request is about travel planning

Include:
- Specific airlines (real carriers that operate that route)
- Realistic departure/arrival times
- Estimated prices based on the destination and season
- Flight duration
- Direct or with stops

If the request doesn't specify origin/destination clearly, mention that more details are needed.""",
        )
        await event_queue.enqueue_event(new_agent_text_message(reply))
        print(f"[FlightAgent] Response sent")

class HotelAgentExecutor(GroqAgentBase):
    async def execute(self, context, event_queue):
        q = extract_text(context.message)
        print(f"[HotelAgent] Processing request...")
        reply = await self.call_llm(
            "You are a hotel recommendation expert. Provide realistic hotel suggestions based on the destination.",
            f"""Based on this travel request, suggest 2-3 hotel options:
{q}

IMPORTANT: Only suggest hotels if a destination is clearly mentioned.

Include:
- Real hotel names or realistic hotel types for that destination
- Specific neighborhood/location
- Price per night appropriate for the destination
- Key amenities
- Star rating

If no destination is specified, state that you need to know where they're traveling to.""",
        )
        await event_queue.enqueue_event(new_agent_text_message(reply))
        print(f"[HotelAgent] Response sent")

class ActivityAgentExecutor(GroqAgentBase):
    async def execute(self, context, event_queue):
        q = extract_text(context.message)
        print(f"[ActivityAgent] Processing request...")
        reply = await self.call_llm(
            "You are a travel activity planner. Suggest activities specific to the destination mentioned.",
            f"""Based on this travel request, suggest activities and experiences:
{q}

IMPORTANT: Only suggest activities if a destination is clearly mentioned.

Provide:
- Specific attractions for that destination (not generic)
- Recommended restaurants/cuisine appropriate for that location
- Local experiences unique to that place
- Estimated costs realistic for that destination
- Timing suggestions

If no destination is mentioned, ask for the location to provide relevant suggestions.""",
        )
        await event_queue.enqueue_event(new_agent_text_message(reply))
        print(f"[ActivityAgent] Response sent")

class CoordinatorAgentExecutor(GroqAgentBase):
    def __init__(self, groq_client: AsyncGroq, agents: Dict[str, str]):
        super().__init__(groq_client)
        self.agents = agents

    async def execute(self, context, event_queue):
        user_text = extract_text(context.message)
        print(f"\n[Coordinator] New request: {user_text}")
        
        intent_prompt = f"""Classify this user message into ONE category:

Message: "{user_text}"

Categories:
1. GREETING - Simple greetings: hi, hello, hey, good morning, what's up
2. HELP - Asking what you can do: what can you do, help, capabilities, how does this work
3. TRAVEL - Mentions any destination, trip, travel, vacation, visit, or planning travel
4. UNCLEAR - Everything else

Rules:
- If it mentions ANY place name (city/country) → TRAVEL
- If it says "trip", "travel", "visit", "vacation", "plan" → TRAVEL  
- If ONLY greeting words → GREETING
- If asking about capabilities → HELP

Respond with ONLY the category word, nothing else."""
        
        intent = await self.call_llm("You classify user intents accurately.", intent_prompt, max_tokens=20)
        intent = intent.strip().upper().split()[0]
        
        print(f"[Coordinator] Intent detected: {intent}")
        
        if "GREET" in intent or intent == "GREETING":
            greeting_response = """👋 Hello! I'm your AI Travel Planner powered by multiple specialized agents.

I can help you plan amazing trips! Just tell me:
• 🌍 Where do you want to go?
• 📅 When are you traveling?
• 💰 What's your budget?
• 🎯 What are your interests?

For example: "Plan a 5-day trip to Paris in March with a budget of $3000. I love art and French cuisine."

How can I help you today?"""
            await event_queue.enqueue_event(new_agent_text_message(greeting_response))
            print(f"[Coordinator] Greeting response sent")
            return
        
        if "HELP" in intent or intent == "HELP":
            help_response = """I'm an AI Travel Planner with specialized agents for:

✈️ **Flight Agent** - Finds the best flight options
🏨 **Hotel Agent** - Recommends accommodations
🎭 **Activity Agent** - Plans activities and experiences

Just describe your travel plans, and I'll coordinate with all agents to create a complete itinerary!

Example: "I want to visit Tokyo for a week in April, budget around $2500, interested in culture and food."

What would you like to know?"""
            await event_queue.enqueue_event(new_agent_text_message(help_response))
            print(f"[Coordinator] Help response sent")
            return
        
        if "TRAVEL" not in intent and "UNCLEAR" in intent:
            clarify_response = """I'm not quite sure what you're looking for. 

I specialize in planning travel itineraries! Tell me about a trip you'd like to take:
• Destination (where do you want to go?)
• Duration (how many days?)
• Budget (how much can you spend?)
• Your interests (what do you enjoy?)

Or ask me questions about how I can help you plan your travels!"""
            await event_queue.enqueue_event(new_agent_text_message(clarify_response))
            print(f"[Coordinator] Clarification response sent")
            return
        
        extract_prompt = f"""Extract travel details from this message:

Message: "{user_text}"

Respond in this format:
Destination: [city/country or "NOT SPECIFIED"]
Duration: [number of days or "NOT SPECIFIED"]
Budget: [amount or "NOT SPECIFIED"]

Keep it brief, one line each."""
        
        extraction = await self.call_llm("You extract travel information.", extract_prompt, max_tokens=100)
        
        if "NOT SPECIFIED" in extraction and "Destination: NOT SPECIFIED" in extraction:
            missing_response = """I'd love to help plan your trip! But I need to know:

🌍 **Where would you like to go?** (This is required)

Also helpful:
📅 When or how many days?
💰 Your budget?
🎯 What interests you?

Example: "I want to visit Barcelona for 4 days in June, budget $2000, I love architecture."

Just tell me your destination and I'll start planning!"""
            await event_queue.enqueue_event(new_agent_text_message(missing_response))
            print(f"[Coordinator] Missing destination response sent")
            return
        
        print(f"[Coordinator] Extracted info: {extraction}")
        results = {}

        async with httpx.AsyncClient(timeout=30.0) as client:
            for name, url in self.agents.items():
                payload = {
                    "jsonrpc": "2.0",
                    "id": uuid.uuid4().hex,
                    "method": "message/send",
                    "params": {
                        "message": {
                            "role": "user",
                            "message_id": uuid.uuid4().hex,
                            "parts": [{"type": "text", "text": user_text}],
                        }
                    },
                }
                try:
                    print(f"[Coordinator] Calling {name}...")
                    r = await client.post(url + "/", json=payload)
                    r.raise_for_status()
                    data = r.json()
                    
                    result = data.get("result", {})
                    if "parts" in result:
                        text_parts = [p.get("text", "") for p in result["parts"] if p.get("kind") == "text"]
                        results[name] = text_parts[0] if text_parts else "(No response)"
                    elif "output" in result:
                        msgs = result.get("output", {}).get("messages", [])
                        results[name] = msgs[0]["parts"][0]["text"] if msgs else "(No response)"
                    else:
                        results[name] = "(Unexpected response format)"
                    
                    print(f"[Coordinator] ✓ Got response from {name}")
                except Exception as e:
                    print(f"[Coordinator] ✗ Error calling {name}: {e}")
                    results[name] = f"(Error: {e})"

        final_prompt = f"""
Flights:
{results.get("FlightAgent", "N/A")}

Hotels:
{results.get("HotelAgent", "N/A")}

Activities:
{results.get("ActivityAgent", "N/A")}

Create a clear, well-formatted travel itinerary combining all the above information.
"""

        print(f"[Coordinator] Compiling final itinerary...")
        final_answer = await self.call_llm(
            "You are a travel coordinator.",
            final_prompt,
            max_tokens=800,
        )

        await event_queue.enqueue_event(new_agent_text_message(final_answer))
        print(f"[Coordinator] Final itinerary sent")

def create_agent_app(name, description, port, executor):
    skill = AgentSkill(
        id=f"{name.lower()}-skill",
        name=name,
        description=description,
        tags=["travel"],
    )

    card = AgentCard(
        name=name,
        description=description,
        version="1.0.0",
        url=f"http://localhost:{port}",
        skills=[skill],
        defaultInputModes=["text"],
        defaultOutputModes=["text"],
        capabilities=AgentCapabilities(streaming=False, turn_based=False),
    )

    return A2AStarletteApplication(
        agent_card=card,
        http_handler=DefaultRequestHandler(
            agent_executor=executor,
            task_store=InMemoryTaskStore(),
        ),
    )

async def start_agents():
    groq_api_key = os.environ.get('GROQ_API_KEY')
    
    if not groq_api_key:
        print("ERROR: GROQ_API_KEY environment variable not set")
        print("Set it with: set GROQ_API_KEY=your-api-key")
        return
    
    groq = AsyncGroq(api_key=groq_api_key)

    agents = [
        (9001, "FlightAgent", "Finds flight options", FlightAgentExecutor(groq)),
        (9002, "HotelAgent", "Finds hotel accommodations", HotelAgentExecutor(groq)),
        (9003, "ActivityAgent", "Plans activities", ActivityAgentExecutor(groq)),
        (    9000,
            "CoordinatorAgent",
            "Coordinates travel planning",
            CoordinatorAgentExecutor(
                groq,
                {
                    "FlightAgent": "http://localhost:9001",
                    "HotelAgent": "http://localhost:9002",
                    "ActivityAgent": "http://localhost:9003",
                },
            ),
        ),
    ]

    async def run(port, name, desc, executor):
        app = create_agent_app(name, desc, port, executor)
        print(f"[{name}] Starting on http://localhost:{port}")
        server = uvicorn.Server(
            uvicorn.Config(app.build(), host="0.0.0.0", port=port, log_level="warning")
        )
        await server.serve()

    print("\n" + "="*60)
    print("A2A TRAVEL MULTI-AGENT SYSTEM")
    print("="*60)
    
    tasks = [run(p, n, d, e) for p, n, d, e in agents]
    
    await asyncio.sleep(2)
    
    print("\n" + "="*60)
    print("ALL AGENTS ONLINE")
    print("="*60)
    print("Coordinator: http://localhost:9000")
    print("Flight Agent: http://localhost:9001")
    print("Hotel Agent: http://localhost:9002")
    print("Activity Agent: http://localhost:9003")
    print("="*60)
    print("\nRun 'python client.py' in another terminal to test")
    print("="*60 + "\n")
    
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    try:
        asyncio.run(start_agents())
    except KeyboardInterrupt:
        print("\nShutting down agents...")