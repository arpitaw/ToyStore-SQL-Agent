# app/main.py
from dotenv import load_dotenv
load_dotenv()  # must run before the auth module reads os.getenv

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_admin import router as admin_router
from app.api.routes_query import router as query_router
from fastapi.middleware.cors import CORSMiddleware
from app.api.auth import router as auth_router

app = FastAPI(title="QueryMind AI - ToyStore Text-to-SQL")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,   # required so the browser sends the cookie
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(query_router)
app.include_router(admin_router)
app.include_router(auth_router)

@app.get("/health")
def health():
    return {"status": "ok"}
