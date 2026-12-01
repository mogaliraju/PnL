#!/usr/bin/env python3
"""Rewrite a .docx without directory entries (they break SharePoint/OneDrive co-editing).
Usage: python3 clean_docx.py file.docx"""
import os, sys, zipfile, tempfile, shutil

path = sys.argv[1]
fd, tmp = tempfile.mkstemp(suffix=".docx")
os.close(fd)
with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
    for item in src.infolist():
        if item.filename.endswith("/"):
            continue
        dst.writestr(item, src.read(item.filename))
shutil.move(tmp, path)
print("Cleaned", path)
