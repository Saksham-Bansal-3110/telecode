from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
import os

app = FastAPI()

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
    # Accept the connection
    await websocket.accept()
    print(f"--> Client {client_id} joined Room {room_id}")

    try:
        # Keep the connection open
        while True:
            # Wait for the browser to send a message
            data = await websocket.receive_text()
            print(f"Room {room_id} | {client_id} sent: {data}")

            # (Temporary Echo) Sent it right back to prove it works
            await websocket.send_text(f"Server received: {data}")

    except WebSocketDisconnect:
        # When the user closes the tab
        print(f"<-- Client {client_id} disconnected from Room {room_id}")
