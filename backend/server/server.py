# server.py - FastAPI WebSocket relay server with Private Rooms
import os
import sys
from fastapi import Body, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from typing import List, Dict

app = FastAPI()

# Enable CORS for cross-origin WebSocket connections
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store connected clients grouped by room_code
# Format: {"room1": [client1, client2], "room2": [client3]}
rooms: Dict[str, List[WebSocket]] = {}

@app.websocket("/ws/{room_code}")
async def websocket_endpoint(websocket: WebSocket, room_code: str):
    await websocket.accept()
    
    # Initialize the room if it doesn't exist
    if room_code not in rooms:
        rooms[room_code] = []
        
    rooms[room_code].append(websocket)
    print(f"Client connected to room '{room_code}'. Room Total: {len(rooms[room_code])}")
    
    try:
        while True:
            # Receive message from this client
            data = await websocket.receive_text()
            
            # Broadcast to all OTHER clients in the SAME room
            for client in rooms[room_code]:
                if client != websocket:
                    await client.send_text(data)
                    
    except WebSocketDisconnect:
        rooms[room_code].remove(websocket)
        print(f"Client disconnected from room '{room_code}'. Room Total: {len(rooms[room_code])}")
        
        # Cleanup empty rooms
        if not rooms[room_code]:
            del rooms[room_code]
            print(f"Room '{room_code}' is now empty and was deleted.")

@app.get("/api/health")
async def health_check():
    return {"status": "running", "active_rooms": len(rooms)}

# Post-match check page (frontend/postgame-check.html): the real reader on boxes the operator draws.
# postgame_check loads OpenCV on first use, so the relay still starts without it. Sync routes run in a
# thread, so a read never holds up the WebSocket relay.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


@app.get("/api/postgame/samples")
def postgame_samples():
    import postgame_check as pc
    return {"samples": pc.samples()}


@app.get("/api/postgame/samples/{name}/boxes")
def postgame_sample_boxes(name: str):
    import postgame_check as pc
    boxes = pc.sample_boxes(name)
    if boxes is None:
        raise HTTPException(404, "unknown sample")
    return boxes


@app.get("/api/postgame/samples/{name}")
def postgame_sample(name: str):
    import postgame_check as pc
    path = pc.sample_path(name)
    if path is None:
        raise HTTPException(404, "unknown sample")
    return FileResponse(path)


@app.post("/api/postgame/image")
async def postgame_image(request: Request):
    import postgame_check as pc
    data = await request.body()
    try:
        image_id, width, height = await run_in_threadpool(pc.store, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": image_id, "width": width, "height": height}


@app.post("/api/postgame/read")
def postgame_read(body: dict = Body(...)):
    import postgame_check as pc
    try:
        return pc.read(str(body.get("id")), body.get("boxes"))
    except KeyError:
        raise HTTPException(409, "image expired: upload it again")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/postgame/pair")
def postgame_pair(body: dict = Body(...)):
    """A check-page read paired with a recorded game's rows (the bot's assign_rows), for the summary preview."""
    import postgame_check as pc
    try:
        return {"players": pc.pair(body.get("read"), body.get("portraits"))}
    except ValueError as e:
        raise HTTPException(400, str(e))

# Mount the frontend directory to serve static files (HTML, JS, CSS, Assets)
# This MUST be added AFTER other routes so it doesn't override them.
frontend_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
else:
    print(f"Warning: Frontend directory not found at {frontend_path}")