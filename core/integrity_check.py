import os


def check_files(file_list):
    for f in file_list:
        if not os.path.exists(f):
            print(f"[!] Файл отсутствует: {f}")
        else:
            print(f"[OK] {f} присутствует")


if __name__ == "__main__":
    check_files(
        [
            "/root/nomis_project/core/response_scheduler.py",
            "/root/nomis_project/core/memory_maintainer.py",
            "/root/nomis_project/core/self_training.py",
        ]
    )
