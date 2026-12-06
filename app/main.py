from fastapi import Depends, FastAPI, Query, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import ConflictError, ResourceNotFound, install_error_handlers
from app.models import Comment, Ticket, TicketPriority, TicketStatus, User
from app.schemas import (
    CommentCreate,
    CommentRead,
    TicketCreate,
    TicketPatch,
    TicketRead,
    TicketReplace,
    UserCreate,
    UserRead,
)

app = FastAPI(
    title="Ticket Management API",
    version="1.0.0",
    description="Persistent ticket API with users, tickets, comments, filtering and pagination.",
)
install_error_handlers(app)


@app.get("/health", tags=["system"])
def health():
    return {"status": "healthy"}


@app.post("/users", response_model=UserRead, status_code=201, tags=["users"])
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    user = User(**payload.model_dump())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A user with this email already exists.")
    db.refresh(user)
    return user


@app.get("/users", response_model=list[UserRead], tags=["users"])
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return db.scalars(select(User).order_by(User.id).offset(skip).limit(limit)).all()


@app.post("/tickets", response_model=TicketRead, status_code=201, tags=["tickets"])
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)):
    if db.get(User, payload.user_id) is None:
        raise ResourceNotFound("User", payload.user_id)
    ticket = Ticket(**payload.model_dump())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@app.get("/tickets", response_model=list[TicketRead], tags=["tickets"])
def list_tickets(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(20, ge=1, le=100, description="Maximum records to return"),
    status: TicketStatus | None = Query(None),
    priority: TicketPriority | None = Query(None),
    db: Session = Depends(get_db),
):
    statement = select(Ticket)
    if status is not None:
        statement = statement.where(Ticket.status == status)
    if priority is not None:
        statement = statement.where(Ticket.priority == priority)
    statement = statement.order_by(Ticket.id).offset(skip).limit(limit)
    return db.scalars(statement).all()


@app.get("/tickets/{ticket_id}", response_model=TicketRead, tags=["tickets"])
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ResourceNotFound("Ticket", ticket_id)
    return ticket


@app.put("/tickets/{ticket_id}", response_model=TicketRead, tags=["tickets"])
def replace_ticket(ticket_id: int, payload: TicketReplace, db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ResourceNotFound("Ticket", ticket_id)
    if db.get(User, payload.user_id) is None:
        raise ResourceNotFound("User", payload.user_id)
    for key, value in payload.model_dump().items():
        setattr(ticket, key, value)
    db.commit()
    db.refresh(ticket)
    return ticket


@app.patch("/tickets/{ticket_id}", response_model=TicketRead, tags=["tickets"])
def patch_ticket(ticket_id: int, payload: TicketPatch, db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ResourceNotFound("Ticket", ticket_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise ConflictError("At least one field must be provided for a partial update.")
    if "user_id" in changes and db.get(User, changes["user_id"]) is None:
        raise ResourceNotFound("User", changes["user_id"])
    for key, value in changes.items():
        if value is None:
            raise ConflictError(f"{key} cannot be null.")
        setattr(ticket, key, value)
    db.commit()
    db.refresh(ticket)
    return ticket


@app.delete("/tickets/{ticket_id}", status_code=204, tags=["tickets"])
def delete_ticket(ticket_id: int, db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ResourceNotFound("Ticket", ticket_id)
    db.delete(ticket)
    db.commit()
    return Response(status_code=204)


@app.post(
    "/tickets/{ticket_id}/comments",
    response_model=CommentRead,
    status_code=201,
    tags=["comments"],
)
def create_comment(ticket_id: int, payload: CommentCreate, db: Session = Depends(get_db)):
    if db.get(Ticket, ticket_id) is None:
        raise ResourceNotFound("Ticket", ticket_id)
    if db.get(User, payload.user_id) is None:
        raise ResourceNotFound("User", payload.user_id)
    comment = Comment(ticket_id=ticket_id, **payload.model_dump())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


@app.get(
    "/tickets/{ticket_id}/comments",
    response_model=list[CommentRead],
    tags=["comments"],
)
def list_comments(ticket_id: int, db: Session = Depends(get_db)):
    if db.get(Ticket, ticket_id) is None:
        raise ResourceNotFound("Ticket", ticket_id)
    statement = select(Comment).where(Comment.ticket_id == ticket_id).order_by(Comment.id)
    return db.scalars(statement).all()
