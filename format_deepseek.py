#!/usr/bin/env python3
"""
DeepSeek Chat Extractor
Takes the raw JSON export and turns it into a clean, readable conversation.
"""

import json
import sys
import os
from pathlib import Path

def extract_from_mapping(mapping_data):
    """Extract messages from a mapping object."""
    messages = []
    nodes = []

    for msg_id, msg_data in mapping_data.items():
        if msg_data.get('message') and msg_data['message'].get('fragments'):
            nodes.append({
                'id': msg_id,
                'parent': msg_data.get('parent'),
                'children': msg_data.get('children', []),
                'fragments': msg_data['message']['fragments'],
                'inserted_at': msg_data['message'].get('inserted_at', '')
            })

    if not nodes:
        return []

    # Find root nodes (no parent or parent='root')
    root_nodes = [n for n in nodes if n['parent'] is None or n['parent'] == 'root']

    if not root_nodes:
        nodes.sort(key=lambda x: x['inserted_at'])
        root_nodes = [nodes[0]] if nodes else []

    def walk_tree(node_id, visited=None):
        if visited is None:
            visited = set()
        if node_id in visited:
            return []
        visited.add(node_id)

        result = []
        node = next((n for n in nodes if n['id'] == node_id), None)
        if node:
            for fragment in node['fragments']:
                msg_type = fragment.get('type', 'UNKNOWN')
                content = fragment.get('content', '')

                if isinstance(content, str):
                    content = content.replace('\\n', '\n').replace('\\"', '"').replace("\\'", "'")

                if msg_type == 'REQUEST':
                    speaker = "You"
                elif msg_type == 'RESPONSE':
                    speaker = "Zephyr"
                elif msg_type == 'SEARCH':
                    speaker = "System (Search)"
                else:
                    speaker = msg_type

                result.append({
                    'speaker': speaker,
                    'content': content,
                    'timestamp': node['inserted_at']
                })

            for child_id in sorted(node['children']):
                result.extend(walk_tree(child_id, visited))

        return result

    all_messages = []
    for root in root_nodes:
        all_messages.extend(walk_tree(root['id']))

    return all_messages

def extract_from_conversation(conv_data):
    """Extract messages from a single conversation object."""
    messages = []

    # Case 1: Has 'mapping' field
    if 'mapping' in conv_data:
        return extract_from_mapping(conv_data['mapping'])

    # Case 2: Has 'messages' field (flat list)
    if 'messages' in conv_data:
        for msg in conv_data['messages']:
            if msg.get('fragments'):
                for fragment in msg['fragments']:
                    msg_type = fragment.get('type', 'UNKNOWN')
                    content = fragment.get('content', '')

                    if isinstance(content, str):
                        content = content.replace('\\n', '\n').replace('\\"', '"').replace("\\'", "'")

                    speaker = "You" if msg_type == 'REQUEST' else "Zephyr" if msg_type == 'RESPONSE' else msg_type
                    messages.append({'speaker': speaker, 'content': content})
        return messages

    # Case 3: Direct mapping structure
    if isinstance(conv_data, dict):
        first_key = next(iter(conv_data.keys())) if conv_data else None
        if first_key and isinstance(conv_data[first_key], dict) and 'message' in conv_data[first_key]:
            return extract_from_mapping(conv_data)

    # Case 4: Try to find any fragments anywhere
    def find_fragments(obj, depth=0):
        results = []
        if depth > 10:
            return results
        if isinstance(obj, dict):
            if 'fragments' in obj and isinstance(obj['fragments'], list):
                for fragment in obj['fragments']:
                    msg_type = fragment.get('type', 'UNKNOWN')
                    content = fragment.get('content', '')
                    if isinstance(content, str):
                        content = content.replace('\\n', '\n').replace('\\"', '"').replace("\\'", "'")
                    speaker = "You" if msg_type == 'REQUEST' else "Zephyr" if msg_type == 'RESPONSE' else msg_type
                    results.append({'speaker': speaker, 'content': content})
            for key, value in obj.items():
                results.extend(find_fragments(value, depth + 1))
        elif isinstance(obj, list):
            for item in obj:
                results.extend(find_fragments(item, depth + 1))
        return results

    return find_fragments(conv_data)

def format_messages(messages):
    """Format messages into a readable text."""
    output = []
    output.append("=" * 80)
    output.append("DEEPSEEK CHAT EXPORT")
    output.append("=" * 80)
    output.append("")

    for msg in messages:
        timestamp = msg.get('timestamp', '')
        speaker = msg['speaker']
        content = msg['content']

        if content and content.strip():
            if timestamp:
                output.append(f"[{speaker}] @ {timestamp}")
            else:
                output.append(f"[{speaker}]")
            output.append("-" * 40)
            output.append(content)
            output.append("")

    return '\n'.join(output)

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 extract_deepseek.py <your_json_file.json>")
        sys.exit(1)

    input_file = sys.argv[1]

    if not os.path.exists(input_file):
        print(f"Error: File '{input_file}' not found.")
        sys.exit(1)

    print(f"Loading {input_file}...")

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    print(f"Data type: {type(data).__name__}")

    all_messages = []

    # Handle top-level list (multiple conversations)
    if isinstance(data, list):
        print(f"Found {len(data)} conversations in list.")
        for i, conv in enumerate(data):
            print(f"  Processing conversation {i+1}...")
            conv_messages = extract_from_conversation(conv)
            print(f"    Found {len(conv_messages)} messages.")
            all_messages.extend(conv_messages)
    else:
        # Single conversation object
        all_messages = extract_from_conversation(data)

    if not all_messages:
        print("No messages found. Checking raw structure...")
        print("First 500 chars of JSON:")
        print(str(data)[:500])
        sys.exit(1)

    print(f"\nTotal messages found: {len(all_messages)}")

    output_file = Path(input_file).stem + "_formatted.txt"

    print(f"Writing to {output_file}...")
    formatted = format_messages(all_messages)

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(formatted)

    print(f"\n✅ DONE! Saved to: {output_file}")

    size_kb = os.path.getsize(output_file) / 1024
    if size_kb > 1024:
        print(f"File size: {size_kb / 1024:.2f} MB")
    else:
        print(f"File size: {size_kb:.2f} KB")

    print("\nPreview (first 20 lines):")
    print("-" * 40)
    preview_lines = formatted.split('\n')[:20]
    for line in preview_lines:
        print(line)
    print("-" * 40)

if __name__ == "__main__":
    main()
