# Lua AI Builder - Frontend (React)

> Modern React frontend for the Lua AI Builder platform

## 🚀 Features

- Modern React with TypeScript
- React Router for navigation
- Better Auth for authentication
- Real-time AI code generation
- Live code preview
- Monaco Editor integration
- Tailwind CSS styling

## 📋 Prerequisites

- **Node.js 18+** and **npm** or **yarn**
- Backend server running (see [Lua-V2 README](../Lua-V2/README.md))

## 🛠️ Installation

### 1. Navigate to Frontend Directory

```bash
cd lua
```

### 2. Install Dependencies

```bash
npm install
```

### 3. Set Up Environment Variables

```bash
# Copy the example env file
cp .env.example .env

# Edit .env with your configuration
nano .env
```

**Required variables:**
- `VITE_LUA_ENGINE_URL` - Backend API URL (e.g., `http://localhost:8000`)
- `BETTER_AUTH_SECRET` - Secret for auth tokens
- `DATABASE_URL` - PostgreSQL for auth

### 4. Start Development Server

```bash
npm run dev
```

Frontend will start on `http://localhost:5173`

## 📁 Project Structure

```
lua/
├── app/
│   ├── components/        # React components
│   │   ├── chat-panel.tsx
│   │   ├── editor-shell.tsx
│   │   ├── preview.tsx
│   │   └── ...
│   ├── routes/           # Route components
│   │   ├── home.tsx
│   │   ├── editor.tsx
│   │   ├── login.tsx
│   │   └── ...
│   ├── stores/           # Zustand stores
│   │   └── prompt-store.ts
│   ├── utils/            # Utility functions
│   │   └── auth.ts
│   └── root.tsx          # Root component
├── public/               # Static assets
├── .env.example          # Environment template
└── vite.config.ts        # Vite configuration
```

## 🔌 Connecting to Backend

Ensure the backend is running first:

```bash
# In Lua-V2 directory
python main.py --serve
```

Then start the frontend:

```bash
# In lua directory
npm run dev
```

## 🧪 Testing

```bash
# Run tests
npm test

# Type check
npm run typecheck

# Lint
npm run lint
```

## 📦 Building for Production

```bash
# Build optimized bundle
npm run build

# Preview production build
npm run preview
```

Output will be in `dist/` directory.

## 🚀 Deployment

### Deploy to Vercel (Recommended)

```bash
# Install Vercel CLI
npm i -g vercel

# Deploy
vercel

# For production
vercel --prod
```

### Deploy to Netlify

```bash
# Build
npm run build

# Deploy dist/ folder to Netlify
```

### Manual Deployment

```bash
# Build
npm run build

# Serve with any static server
npx serve -s dist

# Or use nginx, Apache, etc.
```

## 🔧 Configuration

### Environment Variables

Create `.env` from `.env.example` and configure:

- **VITE_LUA_ENGINE_URL**: Backend API URL
  - Development: `http://localhost:8000`
  - Production: `https://api.yourdomain.com`

- **BETTER_AUTH_SECRET**: Secret for JWT signing
  - Generate: `openssl rand -base64 32`

- **DATABASE_URL**: PostgreSQL for user auth
  - Example: `postgresql://user:pass@localhost:5432/lua_auth?schema=auth`

### Tailwind CSS

Customize theme in `tailwind.config.js`:

```js
export default {
  theme: {
    extend: {
      colors: {
        // Your brand colors
      },
    },
  },
}
```

## 🐛 Troubleshooting

### Backend Connection Failed

1. Check backend is running on correct port
2. Verify `VITE_LUA_ENGINE_URL` in `.env`
3. Check CORS settings in backend

### Build Errors

```bash
# Clear cache and reinstall
rm -rf node_modules package-lock.json
npm install
```

### Type Errors

```bash
# Regenerate types
npm run typecheck
```

## 📝 Development

### Adding Dependencies

```bash
npm install package-name
```

### Code Formatting

```bash
# Format with Prettier
npm run format

# Or use Prettier extension in VS Code
```

### Hot Reload Issues

```bash
# Restart dev server
npm run dev
```

## 🔐 Security Notes

⚠️ **For Production:**

1. Set strong `BETTER_AUTH_SECRET`
2. Use HTTPS (configure in Vite/Vercel/Netlify)
3. Set proper CORS origins in backend
4. Enable CSP headers
5. Never commit `.env` to git

## 🎨 Styling

Using:
- **Tailwind CSS** - Utility-first CSS
- **shadcn/ui** - Beautiful components
- **Lucide Icons** - Icon library

## 📄 License

MIT

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/awesome`)
3. Commit changes (`git commit -m 'Add awesome feature'`)
4. Push to branch (`git push origin feature/awesome`)
5. Open Pull Request
