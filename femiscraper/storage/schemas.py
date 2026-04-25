from pydantic import BaseModel


class Victima(BaseModel):
    nombre: str
    edad: int | None = None


class Agresor(BaseModel):
    nombre: str


class Lugar(BaseModel):
    nombre: str
    tipo: str | None = None
