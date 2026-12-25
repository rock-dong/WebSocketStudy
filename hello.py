from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()

@app.get("/api/health")
async def health():
    return {"online": True}

@app.websocket("/ws")
async def talk(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            msg = await ws.receive_json()
            await ws.send_json({"you_sent": msg})
    except WebSocketDisconnect:
        print("the app left")
