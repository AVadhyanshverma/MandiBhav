#!/bin/bash

# Find and delete all __pycache__ directories within the MandiBhav project
find /home/adhyansh/SaaS/MandiBhav -type d -name "__pycache__" -exec rm -rf {} +

echo "Cleared __pycache__ at $(date)" >> /home/adhyansh/SaaS/MandiBhav/pycache_cleanup.log
