#!/bin/bash

# ScoutScholar - n8n Workflow Import Script
# Imports and activates all workflows from n8n-workflows/

N8N_URL="http://localhost:5678"
API_KEY="REDACTED_JWT_TOKEN"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; }

import_workflow() {
    local file=$1
    local name=$(basename "$file" .json)
    
    log "Importing $name..."
    
    # Read workflow JSON and remove fields that cause import issues
    temp_json=$(mktemp)
    cat "$file" | jq '
        del(.id, .active, .createdAt, .updatedAt, .versionId, .tags) |
        .settings //= {}
    ' > "$temp_json"
    
    # Import via n8n API
    response=$(curl -s -X POST "$N8N_URL/api/v1/workflows" \
        -H "X-N8N-API-KEY: $API_KEY" \
        -H "Content-Type: application/json" \
        -d @"$temp_json")
    
    rm -f "$temp_json"
    
    # Check if import was successful
    workflow_id=$(echo "$response" | jq -r '.id // empty')
    
    if [ -z "$workflow_id" ] || [ "$workflow_id" = "null" ]; then
        error "Failed to import $name: $response"
        return 1
    fi
    
    log "Imported $name (ID: $workflow_id)"
    
    # Activate the workflow
    log "Activating $name..."
    activate_response=$(curl -s -X POST "$N8N_URL/api/v1/workflows/$workflow_id/activate" \
        -H "X-N8N-API-KEY: $API_KEY" \
        -H "Content-Type: application/json")
    
    if echo "$activate_response" | grep -q '"active":true'; then
        log "Activated $name"
    else
        warn "Could not activate $name (may already be active): $activate_response"
    fi
    
    return 0
}

list_workflows() {
    log "Current workflows in n8n:"
    response=$(curl -s -H "X-N8N-API-KEY: $API_KEY" "$N8N_URL/api/v1/workflows")
    echo "$response" | jq -r '.data[] | "  - \(.name) (id: \(.id), active: \(.active))"' 2>/dev/null || echo "  (none or error)"
}

# Main
echo "========================================"
echo "ScoutScholar - n8n Workflow Importer"
echo "========================================"
echo ""

# Check n8n is running
if ! curl -s -o /dev/null -w "%{http_code}" "$N8N_URL" | grep -q "200"; then
    error "n8n is not running at $N8N_URL"
    exit 1
fi

# Test API key
log "Testing API key..."
test_response=$(curl -s -H "X-N8N-API-KEY: $API_KEY" "$N8N_URL/api/v1/workflows")
if echo "$test_response" | jq -e '.data' > /dev/null 2>&1; then
    log "API key is valid"
else
    error "Invalid API key: $test_response"
    exit 1
fi
echo ""

# List current workflows
list_workflows
echo ""

# Import each workflow
WORKFLOW_DIR="/Volumes/Neural/ScoutSSD/n8n-workflows"
workflows=(
    "daily_discovery.json"
    "score_new.json"
    "route_to_tier.json"
    "draft_queue.json"
    "obsidian_watcher.json"
    "deadline_monitor.json"
    "weekly_digest.json"
    "voice_profiler.json"
    "auto_submit_queue.json"
)

success=0
failed=0

for wf in "${workflows[@]}"; do
    if [ -f "$WORKFLOW_DIR/$wf" ]; then
        if import_workflow "$WORKFLOW_DIR/$wf"; then
            ((success++))
        else
            ((failed++))
        fi
    else
        warn "Skipping $wf (not found)"
    fi
    echo ""
done

echo "========================================"
echo "Import complete: $success succeeded, $failed failed"
echo "========================================"

# Final status
echo ""
list_workflows
