#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Quick test to verify bcrypt is installed correctly"""

import sys

try:
    import bcrypt
    print("[OK] bcrypt module imported successfully!")
    
    # Test hashing
    password = "test123"
    hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    print(f"[OK] Password hashing works! Hash: {hashed.decode('utf-8')[:30]}...")
    
    # Test verification
    if bcrypt.checkpw(password.encode('utf-8'), hashed):
        print("[OK] Password verification works!")
    else:
        print("[ERROR] Password verification failed!")
        
    print("\n[SUCCESS] All bcrypt tests passed! You're ready to run security_app.py")
    
except ImportError as e:
    print(f"[ERROR] bcrypt module not found!")
    print(f"   Please install it using: pip install bcrypt")
    print(f"   Error details: {e}")
    sys.exit(1)
except Exception as e:
    print(f"[ERROR] {e}")
    sys.exit(1)
