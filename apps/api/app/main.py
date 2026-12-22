from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.core.config import settings
from app.db.session import engine
from app.modules.auth.router import router as auth_router
from app.modules.people.router import router as people_router
from app.modules.companies.router import router as companies_router
from app.modules.chat.router import router as chat_router
from app.modules.leads.router import router as leads_router
from app.modules.campaigns.router import router as campaigns_router
from app.modules.email_accounts.router import router as email_accounts_router
from app.modules.webhooks.n8n import router as n8n_webhooks_router
from app.modules.crustdata.router import router as crustdata_router
from app.modules.leadgen.router import router as leadgen_router

app = FastAPI(title='PeopleGraph AI API', version='0.1.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(',') if x.strip()],
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PATCH', 'DELETE', 'OPTIONS'],
    allow_headers=['*'],
)
app.include_router(auth_router, prefix='/api/v1')
app.include_router(people_router, prefix='/api/v1')
app.include_router(companies_router, prefix='/api/v1')
app.include_router(chat_router, prefix='/api/v1')
app.include_router(leads_router, prefix='/api/v1')
app.include_router(campaigns_router, prefix='/api/v1')
app.include_router(email_accounts_router, prefix='/api/v1')
app.include_router(n8n_webhooks_router, prefix='/api/v1')
app.include_router(crustdata_router, prefix='/api/v1')
app.include_router(leadgen_router, prefix='/api/v1')

@app.get('/health')
def health():
    with engine.connect() as conn:
        conn.execute(text('SELECT 1'))
    return {'status': 'ok', 'service': 'peoplegraph-api'}
