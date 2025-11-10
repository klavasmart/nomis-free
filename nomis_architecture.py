#!/usr/bin/env python3
import json
import os
from collections import defaultdict

ARCH_FILE = "/root/nomis_project/nomis_architecture.json"


class NomisArchitecture:
    def __init__(self, arch_file=ARCH_FILE):
        if not os.path.exists(arch_file):
            raise FileNotFoundError(
                f"Architecture file not found: {arch_file}")
        with open(arch_file) as f:
            self.arch = json.load(f)

    def list_blocks(self):
        """Возвращает список всех логических блоков"""
        return list(self.arch.keys())

    def list_files(self, block=None):
        """Возвращает список файлов. Если block=None — все файлы"""
        if block:
            return [f["path"] for f in self.arch.get(block, [])]
        files = []
        for b in self.arch:
            files.extend([f["path"] for f in self.arch[b]])
        return files

    def get_file_info(self, file_path):
        """Возвращает полную информацию о файле"""
        for block in self.arch:
            for f in self.arch[block]:
                if f["path"] == file_path:
                    return f
        return None

    def build_dependency_graph(self):
        """Строит граф зависимостей {файл: [список взаимодействий]}"""
        graph = defaultdict(list)
        for block in self.arch:
            for f in self.arch[block]:
                for dep in f.get("interacts_with", []):
                    graph[f["path"]].append(dep)
        return graph

    def print_dependency_graph(self):
        graph = self.build_dependency_graph()
        print("=== Nomis Dependency Graph ===")
        for k, v in graph.items():
            print(f"{k}:")
            for dep in v:
                print(f"  -> {dep}")
        print("=== End of Graph ===")


if __name__ == "__main__":
    na = NomisArchitecture()
    print("Blocks:", na.list_blocks())
    print("All files count:", len(na.list_files()))
    na.print_dependency_graph()
