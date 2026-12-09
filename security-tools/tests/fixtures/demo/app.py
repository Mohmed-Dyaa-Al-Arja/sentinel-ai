import os, subprocess, hashlib
AWS_KEY = "AKIAQ3XK7M2PW9RT4HVB"
API_TOKEN = "ghp_k3J9xQ2mZp7LwR5tVb8NcY1dFhA4sGu6eXoT"
def f(user_input, cur, i):
    r = eval(user_input)
    cur.execute(f"SELECT * FROM t WHERE id={i}")
    subprocess.run(user_input, shell=True)
    return hashlib.md5(b"x").hexdigest()
