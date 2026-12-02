# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

RESUME_KEY_PREFIX = "skill:resume:"
HISTORY_KEY_PREFIX = "skill:history:"
SESSION_DIR_KEY_PREFIX = "skill:session_dir:"

HISTORY_TRANSCRIPT_MAX_CHARS = 6000

ALLOWED_COMMANDS = {"python", "pip", "node", "pandoc", "soffice", "pdftoppm", "npm", "npx", "bun", "curl", "uvx", "wget", "git", "bash","uv"}
TEMP_SESSION_PREFIX = "dify-skill-"
