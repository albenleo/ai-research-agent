import asyncio
from contextlib import asynccontextmanager
import json

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from agent import research_agent, run_agent
from config import MAX_STEPS, validate_config
from logger import logger
from schemas import ChatRequest, ChatResponse
from validation import validate_topic


@asynccontextmanager
async def lifespan(app: FastAPI):
    warnings = validate_config()
    for warning in warnings:
        logger.warning(warning)
    logger.info("Starting Research AI server")
    yield
    logger.info("Shutting down Research AI server")


app = FastAPI(
    title="Research AI Agent",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/")
async def home():
    return FileResponse("frontend/index.html")


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    logger.info("Received /chat request")
    try:
        result = await run_in_threadpool(run_agent, request.message)
        return ChatResponse(response=result)
    except ValueError as exc:
        logger.warning("Invalid /chat request: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unhandled error in /chat")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/research")
async def research(topic: str):
    try:
        validated_topic = validate_topic(topic)
    except ValueError as exc:
        logger.warning("Invalid /research topic: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info("Received /research SSE request for topic=%r", validated_topic)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict] = asyncio.Queue()

    def progress_callback(event: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def run_pipeline() -> str | None:
        return research_agent(
            user_request=validated_topic,
            max_steps=MAX_STEPS,
            progress_callback=progress_callback,
        )

    async def event_stream():
        task = asyncio.create_task(asyncio.to_thread(run_pipeline))

        while True:
            if task.done() and queue.empty():
                break

            try:
                event = await asyncio.wait_for(queue.get(), timeout=0.5)
                yield f"data: {json.dumps(event)}\n\n"
            except TimeoutError:
                continue

        try:
            await task
        except Exception as err:
            logger.exception("Unhandled error in /research stream")
            yield f"data: {json.dumps({'type': 'error', 'message': str(err)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
