#!/bin/bash

# CCTV Dashboard Startup Script
# Runs Flask app and ngrok together

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting CCTV Dashboard...${NC}"

# Check if .env exists
if [ ! -f .env ]; then
    echo -e "${RED}Error: .env file not found${NC}"
    echo "Run: cp .env.example .env"
    exit 1
fi

# Check if ngrok is installed
if ! command -v ngrok &> /dev/null; then
    echo -e "${RED}Error: ngrok is not installed${NC}"
    echo "Install from: https://ngrok.com/download"
    exit 1
fi

# Create PID file directory
mkdir -p .run

# Start Flask app
echo -e "${YELLOW}Starting Flask app on port 5555...${NC}"
python app.py > .run/flask.log 2>&1 &
FLASK_PID=$!
echo $FLASK_PID > .run/flask.pid
echo -e "${GREEN}Flask app started (PID: $FLASK_PID)${NC}"

# Wait for Flask to start
sleep 3

# Start ngrok
echo -e "${YELLOW}Starting ngrok tunnel...${NC}"
ngrok http 5555 --log=stdout > .run/ngrok.log 2>&1 &
NGROK_PID=$!
echo $NGROK_PID > .run/ngrok.pid
echo -e "${GREEN}Ngrok started (PID: $NGROK_PID)${NC}"

# Wait for ngrok to initialize
sleep 2

# Try to get ngrok public URL
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}CCTV Dashboard is running!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "Local:  ${YELLOW}http://localhost:5555${NC}"

# Try to fetch ngrok URL from API
NGROK_URL=$(curl -s http://localhost:4040/api/tunnels | grep -o '"public_url":"https://[^"]*' | grep -o 'https://[^"]*' | head -1 || echo "")

if [ -n "$NGROK_URL" ]; then
    echo -e "Public: ${YELLOW}${NGROK_URL}${NC}"
else
    echo -e "Public: ${YELLOW}Check ngrok dashboard at http://localhost:4040${NC}"
fi

echo ""
echo -e "Logs:"
echo -e "  Flask:  tail -f .run/flask.log"
echo -e "  Ngrok:  tail -f .run/ngrok.log"
echo ""
echo -e "${RED}Press Ctrl+C to stop both services${NC}"
echo ""

# Function to cleanup on exit
cleanup() {
    echo ""
    echo -e "${YELLOW}Stopping services...${NC}"

    if [ -f .run/flask.pid ]; then
        kill $(cat .run/flask.pid) 2>/dev/null || true
        rm .run/flask.pid
        echo -e "${GREEN}Flask stopped${NC}"
    fi

    if [ -f .run/ngrok.pid ]; then
        kill $(cat .run/ngrok.pid) 2>/dev/null || true
        rm .run/ngrok.pid
        echo -e "${GREEN}Ngrok stopped${NC}"
    fi

    exit 0
}

# Trap Ctrl+C and cleanup
trap cleanup INT TERM

# Wait for processes
wait $FLASK_PID $NGROK_PID
