# Lua AI Builder - Backend (Python)

> AI-powered code generation engine using Google Gemini and E2B sandboxes

## 🚀 Features

- AI code generation with Google Gemini 2.5 Pro
- Live code execution in E2B sandboxes
- Real-time streaming responses
- Database persistence with Prisma
- FastAPI REST API

## 📋 Prerequisites

- **Python 3.11+** (using `venv` or `conda`)
- **PostgreSQL** database
- **Google Gemini API key**
- **E2B API key** (for code sandboxes)

## 🛠️ Installation

### 1. Clone the Repository

```bash
cd Lua-V2
```

### 2. Create Virtual Environment

```bash
# Create venv
python3 -m venv .venv

# Activate (macOS/Linux)
source .venv/bin/activate

# Activate (Windows)
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

```bash
# Copy the example env file
cp .env.example .env

# Edit .env with your credentials
nano .env  # or vim, code, etc.
```

**Required variables:**
- `DATABASE_URL` - PostgreSQL connection string
- `DIRECT_URL` - Direct PostgreSQL connection (for migrations)
- `GEMINI_API_KEY` - Get from [Google AI Studio](https://aistudio.google.com/apikey)
- `E2B_API_KEY` - Get from [E2B](https://e2b.dev)

### 5. Set Up Database

```bash
# Generate Prisma client
prisma generate

# Run migrations
prisma migrate deploy

# (Optional) Push schema changes
prisma db push
```

### 6. Start the Server

#### Development Mode:
```bash
python main.py --serve
```

Server will start on `http://localhost:8000`

#### Production Mode:
```bash
uvicorn src.server:app --host 0.0.0.0 --port 8000 --workers 4
```

## 📁 Project Structure

```
Lua-V2/
├── src/
│   ├── agent/          # AI agent logic
│   │   └── core.py     # DeepAgent implementation
│   ├── config/         # Configuration
│   │   └── settings.py # Environment config
│   ├── database/       # Database client
│   │   └── client.py   # Prisma client
│   ├── functions/      # Business logic
│   │   ├── generate.py # Code generation
│   │   └── projects.py # Project management
│   ├── sandbox/        # E2B sandbox manager
│   │   └── manager.py
│   └── server.py       # FastAPI application
├── prisma/
│   └── schema.prisma   # Database schema
├── main.py             # Entry point
└── requirements.txt    # Python dependencies
```

## 🔌 API Endpoints

### Health Check
```bash
GET /health
```

### Generate Code
```bash
POST /api/generate
Content-Type: application/json

{
  "prompt": "create a landing page",
  "project_id": "xxx",
  "user_id": "yyy"
}
```

### List Projects
```bash
GET /api/projects?user_id={userId}
```

### Create Project
```bash
POST /api/projects
Content-Type: application/json

{
  "user_id": "xxx",
  "name": "My Project",
  "description": "Optional description"
}
```

### Get Project Files
```bash
GET /api/projects/{projectId}/files
```

### Get Project Messages
```bash
GET /api/projects/{projectId}/messages
```

### Start Project Preview
```bash
POST /api/projects/{projectId}/preview
```

## 🧪 Testing

```bash
# Test database connection
python -c "from src.database.client import db; import asyncio; asyncio.run(db.connect()); print('✅ Connected')"

# Test API
curl http://localhost:8000/health
```

## 🔧 Configuration

### Database
Update `DATABASE_URL` in `.env`:
```
postgresql://USER:PASSWORD@HOST:5432/DATABASE?schema=public
```

### Google Gemini
1. Get API key from [Google AI Studio](https://aistudio.google.com/apikey)
2. Add to `.env`: `GEMINI_API_KEY=your_key_here`

### E2B Sandbox
1. Sign up at [e2b.dev](https://e2b.dev)
2. Get API key
3. Add to `.env`: `E2B_API_KEY=your_key_here`

## 🐛 Troubleshooting

### Port Already in Use
```bash
# Find and kill process on port 8000
lsof -ti:8000 | xargs kill -9
```

### Prisma Client Not Found
```bash
prisma generate
```

### Database Connection Issues
- Check PostgreSQL is running
- Verify DATABASE_URL format
- Ensure database exists

### Module Not Found
```bash
# Reinstall dependencies
pip install -r requirements.txt --force-reinstall
```

## 📝 Development

### Adding New Dependencies
```bash
pip install package_name
pip freeze > requirements.txt
```

### Database Schema Changes
```bash
# After editing schema.prisma
prisma migrate dev --name description_of_change
prisma generate
```

### View Logs
Logs print to console. For production, redirect to file:
```bash
python main.py --serve > logs/server.log 2>&1
```

## 🚀 Deployment

### Using Docker (Recommended)
```bash
# Build image
docker build -t lua-backend .

# Run container
docker run -p 8000:8000 --env-file .env lua-backend
```

### Using systemd (Linux)
Create `/etc/systemd/system/lua-backend.service`:
```ini
[Unit]
Description=Lua AI Backend
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/path/to/Lua-V2
Environment=PATH=/path/to/Lua-V2/.venv/bin
ExecStart=/path/to/Lua-V2/.venv/bin/python main.py --serve
Restart=always

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl daemon-reload
sudo systemctl enable lua-backend
sudo systemctl start lua-backend
```

## 🔐 Security Notes

⚠️ **IMPORTANT:** This is a development setup. For production:

1. **Enable authentication** on all endpoints
2. **Configure CORS** to whitelist specific origins
3. **Add rate limiting** to prevent abuse
4. **Use HTTPS** (TLS/SSL certificates)
5. **Set secrets in environment** (never commit .env)
6. **Implement input validation**
7. **Add monitoring/logging** (Sentry, Datadog)

See [security_audit.md](security_audit.md) for full security review.

## 📄 License

MIT

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing`)
5. Open Pull Request

## 📧 Support

For issues and questions, open a GitHub issue.
