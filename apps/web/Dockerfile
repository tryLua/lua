FROM node:20-alpine AS development-dependencies-env
COPY . /app
WORKDIR /app
RUN npm ci && npx prisma generate

FROM node:20-alpine AS production-dependencies-env
COPY ./package.json package-lock.json /app/
COPY ./prisma /app/prisma
WORKDIR /app
RUN npm ci --omit=dev

FROM node:20-alpine AS build-env
COPY . /app/
COPY --from=development-dependencies-env /app/node_modules /app/node_modules
WORKDIR /app

# Accept build-time argument for API URL (embedded into client bundle)
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL

# Generate Prisma client before building
RUN npx prisma generate

RUN npm run build

FROM node:20-alpine
COPY ./package.json package-lock.json /app/
COPY ./prisma /app/prisma
COPY --from=production-dependencies-env /app/node_modules /app/node_modules
COPY --from=build-env /app/build /app/build
WORKDIR /app
ENV PORT=8080
EXPOSE 8080

# Copy migration and startup script
COPY docker-entrypoint.sh .
RUN chmod +x docker-entrypoint.sh

# Run with entrypoint to handle migrations
ENTRYPOINT ["./docker-entrypoint.sh"]