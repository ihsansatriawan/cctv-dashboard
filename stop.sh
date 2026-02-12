#!/bin/bash

# CCTV Dashboard Stop Script
# Stops Flask app and ngrok if running

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${YELLOW}Stopping CCTV Dashboard services...${NC}"

# Stop Flask
if [ -f .run/flask.pid ]; then
    PID=$(cat .run/flask.pid)
    if kill -0 $PID 2>/dev/null; then
        kill $PID
        echo -e "${GREEN}Flask stopped (PID: $PID)${NC}"
    else
        echo -e "${YELLOW}Flask not running${NC}"
    fi
    rm .run/flask.pid
else
    echo -e "${YELLOW}No Flask PID file found${NC}"
fi

# Stop ngrok
if [ -f .run/ngrok.pid ]; then
    PID=$(cat .run/ngrok.pid)
    if kill -0 $PID 2>/dev/null; then
        kill $PID
        echo -e "${GREEN}Ngrok stopped (PID: $PID)${NC}"
    else
        echo -e "${YELLOW}Ngrok not running${NC}"
    fi
    rm .run/ngrok.pid
else
    echo -e "${YELLOW}No Ngrok PID file found${NC}"
fi

echo -e "${GREEN}Done${NC}"
