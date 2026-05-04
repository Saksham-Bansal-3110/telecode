from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
import os
import json
import asyncio
import random

app = FastAPI()

# Problems Database
PROBLEMS = [
    {
        "id": "p1",
        "title": "Array Summation",
        "tags": ["ARRAYS", "MATH"],
        "description": "Given an array of integers <code>nums</code> and an integer <code>target</code>, return indices of the two numbers such that they add up to <code>target</code>.<br><br>Assume exactly one solution exists.",
        "templates": {
            "python": "class Solution:\n    def twoSum(self, nums: list[int], target: int) -> list[int]:\n        # Write your logic here\n        pass",
            "java": "class Solution {\n    public int[] twoSum(int[] nums, int target) {\n        // Write your logic here\n        return new int[]{};\n    }\n}"
        }
    },
    {
        "id": "p2",
        "title": "Reverse the Matrix",
        "tags": ["STRINGS", "LOGIC"],
        "description": "Write a function that reverses a string. The input string is given as an array of characters <code>s</code>.<br><br>You must do this by modifying the input array in-place with O(1) extra memory.",
        "templates": {
            "python": "class Solution:\n    def reverseString(self, s: list[str]) -> None:\n        \"\"\"\n        Do not return anything, modify s in-place instead.\n        \"\"\"\n        pass",
            "java": "class Solution {\n    public void reverseString(char[] s) {\n        // Write your logic here\n    }\n}"
        }
    }
]

# The In-memory database & manager
class ConnectionManager:
    def __init__(self):
        # Dictionary : {"room_id" : {"players" : {"neo": <WebSocket>}, "state": "lobby"}}
        self.rooms: dict = {}

    async def connect(self, websocket: WebSocket, room_id: str, client_id: str):
        await websocket.accept()

        if room_id not in self.rooms:
            self.rooms[room_id] = {
                "players": {},
                "state": "lobby",
                "time_left": 0,
                "submissions": {}
            }

        self.rooms[room_id]["players"][client_id] = websocket
        print(f"--> Client {client_id} joined Room {room_id}")

    def disconnect(self, room_id: str, client_id: str):
        if room_id in self.rooms:
            if client_id in self.rooms[room_id]["players"]:
                del self.rooms[room_id]["players"][client_id]
                print(f"<-- Client {client_id} disconnected from Room {room_id}")

            if len(self.rooms[room_id]["players"]) == 0:
                del self.rooms[room_id]
                print(f"Room {room_id} deleted due to no players")

    async def broadcast(self, room_id: str, message: dict):
        if room_id in self.rooms:
            for connection in self.rooms[room_id]["players"].values():
                await connection.send_json(message)

    def get_active_players(self, room_id: str) -> list:
        if room_id in self.rooms:
            return list(self.rooms[room_id]["players"].keys())
        return []
    
    async def start_game(self, room_id: str):
        if room_id in self.rooms:
            self.rooms[room_id]["state"] = "coding"
            self.rooms[room_id]["time_left"] = 60
            self.rooms[room_id]["submissions"] = {}

            self.rooms[room_id]["player_states"] = {}

            # Loop through every player currently sitting in the room
            for client_id, connection in self.rooms[room_id]["players"].items():
                
                # Pick a random problem for THIS specific player
                selected_problem = random.choice(PROBLEMS)
                
                # Save the problem to their private state in our in-memory DB
                self.rooms[room_id]["player_states"][client_id] = {
                    "current_problem": selected_problem
                }
                
                # Send a direct, private JSON message to their specific browser tab
                await connection.send_json({
                    "type": "game_start",
                    "message": "The match has begun!",
                    "problem": selected_problem
                })

            # Timer loop 
            asyncio.create_task(self.run_timer(room_id))

    async def run_timer(self, room_id: str):
        while room_id in self.rooms and self.rooms[room_id]["time_left"] > 0:
            await asyncio.sleep(1)
            self.rooms[room_id]["time_left"] -= 1

            await self.broadcast(room_id, {
                "type" : "timer_update",
                "time_left": self.rooms[room_id]["time_left"]
            })

        # When time hits 0
        if room_id in self.rooms and self.rooms[room_id]["state"] == "coding":
            await self.trigger_collection(room_id)

    async def end_game(self, room_id: str):
        if room_id in self.rooms and self.rooms[room_id]["state"] == "coding":
            self.rooms[room_id]["state"] = "review"
            self.rooms[room_id]["time_left"] = 0

            await self.broadcast(room_id, {
                "type": "game_over",
                "message": "Match concluded!",
                "submissions": self.rooms[room_id]["submissions"]
            })

    async def handle_early_submit(self, room_id: str, client_id: str, code: str):
        if room_id in self.rooms and self.rooms[room_id]["state"] == "coding":
            self.rooms[room_id]["submissions"][client_id] = code

            if client_id in self.rooms[room_id]["player_states"]:
                self.rooms[room_id]["player_states"][client_id]["submission"] = "waiting"

            
            total_players = len(self.rooms[room_id]["players"])
            total_submissions = len(self.rooms[room_id]["submissions"])

            if total_submissions >= total_players:
                await self.trigger_collection(room_id)
            else:
                await self.broadcast(room_id, {
                    "type": "room_update",
                    "players": self.get_active_players(room_id),
                    "message": f"[System] {client_id} has submitted their code!"
                })

    async def trigger_collection(self, room_id: str):
        if room_id in self.rooms:
            self.rooms[room_id]["state"] = "collecting"
            await self.broadcast(room_id, {
                "type": "force_collect"
            })

    async def handle_final_submit(self, room_id: str, client_id: str, code: str):
        if room_id in self.rooms and self.rooms[room_id]["state"] == "collecting":
            self.rooms[room_id]["submissions"][client_id] = code

            if len(self.rooms[room_id]["submissions"]) >= len(self.rooms[room_id]["players"]):
                await self.execute_swap(room_id)

    async def execute_swap(self, room_id: str):
        room = self.rooms[room_id]
        room["state"] = "phase_2"

        room["time_left"] = 60 
        room["submissions"] = {}

        players = list(room["players"].keys())
        total_players = len(players)

        swapped_data = {}
        for i in range(total_players):
            giver = players[i]
            receiver = players[(i + 1) % total_players]

            swapped_data[receiver] = {
                "from_hacker": giver,
                "code": room["submissions"].get(giver, ""),
                "problem": room["player_states"][giver]["current_problem"]
            }

        for client_id, connection in room["players"].items():
            payload = swapped_data[client_id]
            await connection.send_json({
                "type": "phase_2_start",
                "partner": payload["from_hacker"],
                "code": payload["code"],
                "problem": payload["problem"]
            })

        asyncio.create_task(self.run_timer(room_id))

# Start the connection manager
manager = ConnectionManager()

# HTTP Route: Serve the frontend
@app.get("/")
async def get_frontend():
    # Reads the index.html file and sends it to the browser

    file_path = os.path.join(os.path.dirname(__file__), "index.html")

    with open(file_path, "r") as f:
        html_content = f.read()

    return HTMLResponse(content=html_content, status_code=200)

# WebSocket Route: Handle the real-time connection
@app.websocket("/ws/{room_id}/{client_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, client_id: str):
    """
    Accepts the WebSocket connectin
    The URL froces the frontend to provide a room_id and client_id
    """
    # Use the manager to connect the user
    await manager.connect(websocket, room_id, client_id)
    print(f"[+] {client_id} joined {room_id}. Total players: {len(manager.rooms[room_id]['players'])}")

    players = manager.get_active_players(room_id)
    await manager.broadcast(room_id, {
        "type": "room_update",
        "players": players,
        "message": f"[System] {client_id} joined the mainframe."
    })

    try:
        # Keep the connection open
        while True:
            # Wait for the browser to send a message
            raw_data = await websocket.receive_text()
            data = json.loads(raw_data)
            print(f"Room {room_id} | {client_id} sent: {data}")

            if data.get("action") == "start_game":
                print(f"[{room_id}] Game started by {client_id}")
                await manager.start_game(room_id)

            elif data.get("action") == "early_submit":
                print(f"[{room_id}] {client_id} locked in early.")
                await manager.handle_early_submit(room_id, client_id, data.get("code"))

            elif data.get("action") == "final_submit":
                print(f"[{room_id}] {client_id} submitted final code.")
                await manager.handle_final_submit(room_id, client_id, data.get("code"))

    except WebSocketDisconnect:
        # When the user closes the tab
        manager.disconnect(room_id, client_id)
        print(f"<-- Client {client_id} disconnected from Room {room_id}")

        players = manager.get_active_players(room_id)
        if players:
            await manager.broadcast(room_id, {
                "type": "room_update",
                "players": players,
                "message": f"[System] {client_id} disconnected."
            })
