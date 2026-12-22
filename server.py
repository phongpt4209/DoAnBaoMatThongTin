import sqlite3
import uuid
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="CSE Metadata & Access Control Server")
DB_PATH = "metadata.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    public_key TEXT NOT NULL
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS files (
                    file_id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    cloud_object_name TEXT NOT NULL
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS permissions (
                    file_id TEXT NOT NULL,
                    username TEXT NOT NULL,
                    wrapped_dek TEXT NOT NULL,
                    PRIMARY KEY (file_id, username)
                )""")
    conn.commit()
    conn.close()


init_db()


class RegisterReq(BaseModel):
    username: str
    public_key: str


class FileUploadReq(BaseModel):
    owner: str
    cloud_object_name: str
    wrapped_dek: str


class ShareReq(BaseModel):
    file_id: str
    owner: str
    target_user: str
    wrapped_dek_for_target: str


class RevokeReq(BaseModel):
    file_id: str
    owner: str
    target_user: str
    new_cloud_object_name: str
    updated_wrapped_deks: dict[str, str]  # {username: new_wrapped_dek}


@app.post("/register")
def register(req: RegisterReq):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO users VALUES (?, ?)", (req.username, req.public_key))
    conn.commit()
    conn.close()
    return {"status": "ok", "username": req.username}


@app.get("/users/{username}/public_key")
def get_public_key(username: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT public_key FROM users WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Không tìm thấy người dùng")
    return {"username": username, "public_key": row[0]}


@app.post("/files")
def create_file_record(req: FileUploadReq):
    file_id = str(uuid.uuid4())[:8]
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO files VALUES (?, ?, ?)", (file_id, req.owner, req.cloud_object_name))
    c.execute("INSERT INTO permissions VALUES (?, ?, ?)", (file_id, req.owner, req.wrapped_dek))
    conn.commit()
    conn.close()
    return {"file_id": file_id}


@app.get("/files/{username}")
def list_accessible_files(username: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT f.file_id, f.owner, f.cloud_object_name, p.wrapped_dek
        FROM files f JOIN permissions p ON f.file_id = p.file_id
        WHERE p.username = ?
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [
        {"file_id": r[0], "owner": r[1], "cloud_object_name": r[2], "wrapped_dek": r[3]}
        for r in rows
    ]


@app.get("/files/{file_id}/recipients")
def get_file_recipients(file_id: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT username FROM permissions WHERE file_id = ?", (file_id,))
    users = [r[0] for r in c.fetchall()]
    conn.close()
    return {"recipients": users}


@app.post("/share")
def share_file(req: ShareReq):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owner FROM files WHERE file_id = ?", (req.file_id,))
    row = c.fetchone()
    if not row or row[0] != req.owner:
        conn.close()
        raise HTTPException(403, "Chỉ chủ sở hữu mới có quyền chia sẻ")
    c.execute(
        "INSERT OR REPLACE INTO permissions VALUES (?, ?, ?)",
        (req.file_id, req.target_user, req.wrapped_dek_for_target),
    )
    conn.commit()
    conn.close()
    return {"status": "shared"}


@app.post("/revoke")
def revoke_access(req: RevokeReq):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owner FROM files WHERE file_id = ?", (req.file_id,))
    row = c.fetchone()
    if not row or row[0] != req.owner:
        conn.close()
        raise HTTPException(403, "Chỉ chủ sở hữu mới có quyền thu hồi")

    # Cập nhật tên object mới sau khi Client tái mã hóa và xóa toàn bộ quyền cũ
    c.execute(
        "UPDATE files SET cloud_object_name = ? WHERE file_id = ?",
        (req.new_cloud_object_name, req.file_id),
    )
    c.execute("DELETE FROM permissions WHERE file_id = ?", (req.file_id,))
    for user, w_dek in req.updated_wrapped_deks.items():
        c.execute("INSERT INTO permissions VALUES (?, ?, ?)", (req.file_id, user, w_dek))

    conn.commit()
    conn.close()
    return {"status": "revoked_and_reencrypted"}
