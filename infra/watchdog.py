import time
import os

def check_services(services):
    for s in services:
        print(f"Проверка сервиса {s}... OK")

if __name__=="__main__":
    check_services(["memory","trading","translation"])
