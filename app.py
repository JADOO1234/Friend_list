from flask import Flask, request, jsonify
import requests
import json
import base64
from datetime import datetime
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import warnings
import re

app = Flask(__name__)

# ================= AES ENCRYPTION/DECRYPTION =================
AES_KEY = b'Yg&tc%DEuh6%Zc^8'
AES_IV = b'6oyZDr22E3ychjM%'

def encrypt_aes_cbc(data):
    cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_IV)
    padded_data = pad(data, AES.block_size)
    return cipher.encrypt(padded_data)

def decrypt_aes_cbc(encrypted_data):
    try:
        cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_IV)
        decrypted = cipher.decrypt(encrypted_data)
        return unpad(decrypted, AES.block_size)
    except:
        try:
            cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_IV)
            return cipher.decrypt(encrypted_data)
        except:
            return None

# ================= TOKEN VALIDATION =================
def validate_token(token):
    """Validate JWT token and extract user info"""
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return False, "Invalid token format"
        
        payload = parts[1]
        missing_padding = len(payload) % 4
        if missing_padding:
            payload += '=' * (4 - missing_padding)
        
        decoded = base64.b64decode(payload)
        data = json.loads(decoded)
        
        exp = data.get('exp')
        if exp and exp < datetime.now().timestamp():
            return False, "Token expired"
        
        # Properly decode Unicode in nickname
        nickname = data.get('nickname', 'Unknown')
        if isinstance(nickname, str):
            # Nickname is already a string, no need to decode
            pass
        
        user_info = {
            "uid": data.get('account_id', 'Unknown'),
            "name": nickname,
            "level": data.get('level', 'Unknown'),
            "expiration": datetime.fromtimestamp(exp).isoformat() if exp else 'Unknown'
        }
        
        return True, user_info
    
    except Exception as e:
        return False, f"Token validation error: {str(e)}"

# ================= ACCOUNT INFO FUNCTION =================
def get_account_info(uid, region="ind"):
    """Get detailed account information from external API"""
    url = f"https://info-ob49.vercel.app/api/account/?uid={uid}&region={region}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            return r.json()
        return {"error": f"Failed to fetch account info for {uid}", "status_code": r.status_code}
    except Exception as e:
        return {"error": str(e)}

# ================= IMPROVED FRIENDS EXTRACTION =================
def get_friends_with_details(token):
    """Get friends list with detailed information for each friend"""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "UnityPlayer/2022.3.47f1",
        "ReleaseVersion": "OB51",
        "X-Unity-Version": "2022.3.47f1",
        "X-GA": "v1 1",
    }
    
    all_friends = []
    
    # Only use the main friends endpoint
    endpoint = "https://client.ind.freefiremobile.com/GetFriend"
    payload = b'\x08\x00'
    encrypted = encrypt_aes_cbc(payload)
    
    try:
        response = requests.post(
            endpoint,
            headers=headers,
            data=encrypted,
            timeout=10
        )
        
        print(f"Response status: {response.status_code}")
        print(f"Response length: {len(response.content)} bytes")
        
        if response.status_code == 200:
            # Try to decrypt
            decrypted = decrypt_aes_cbc(response.content)
            
            if decrypted:
                print(f"Decrypted length: {len(decrypted)} bytes")
                # Save raw response for debugging
                with open('debug_response.bin', 'wb') as f:
                    f.write(response.content)
                
                # Try different parsing methods
                friends_data = parse_friends_response_improved(decrypted)
                print(f"Found {len(friends_data)} friends in response")
                
                # Get detailed info for each friend
                for friend in friends_data:
                    if 'uid' in friend and friend['uid'] and friend['uid'] != 'Unknown':
                        print(f"Getting info for UID: {friend['uid']}")
                        account_info = get_account_info(friend['uid'], "ind")
                        friend_info = {
                            "uid": friend['uid'],
                            "name": friend.get('name', 'Unknown'),
                            "details": extract_account_details(account_info)
                        }
                        all_friends.append(friend_info)
            else:
                print("Failed to decrypt response")
                # Try to parse anyway
                friends_data = parse_friends_response_improved(response.content)
                for friend in friends_data:
                    if 'uid' in friend and friend['uid']:
                        friend_info = {
                            "uid": friend['uid'],
                            "name": friend.get('name', 'Unknown'),
                            "details": {"note": "Could not fetch detailed info"}
                        }
                        all_friends.append(friend_info)
    except Exception as e:
        print(f"Error fetching friends: {e}")
        import traceback
        traceback.print_exc()
    
    return all_friends

def parse_friends_response_improved(data):
    """Improved parsing of friends response"""
    friends = []
    
    try:
        # Convert to string for regex parsing
        if isinstance(data, bytes):
            content_str = data.decode('latin-1', errors='ignore')
        else:
            content_str = str(data)
        
        print(f"Content sample (first 500 chars): {content_str[:500]}")
        
        # Method 1: Look for UID patterns in protobuf-like data
        # UIDs in FreeFire are typically 10-11 digits starting with 1
        uid_pattern = r'1\d{9,10}'
        all_uids = re.findall(uid_pattern, content_str)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_uids = []
        for uid in all_uids:
            if uid not in seen:
                seen.add(uid)
                unique_uids.append(uid)
        
        print(f"Found {len(unique_uids)} unique UIDs: {unique_uids[:10]}")
        
        # Method 2: Look for nicknames (between certain markers)
        # Nicknames often appear with UIDs
        name_patterns = [
            r'nickname[=\s:]+([^\s,}"\']+)',
            r'name[=\s:]+([^\s,}"\']+)',
            r'"nickname"\s*:\s*"([^"]+)"',
            r'"name"\s*:\s*"([^"]+)"',
        ]
        
        names = []
        for pattern in name_patterns:
            found = re.findall(pattern, content_str, re.IGNORECASE)
            names.extend(found)
        
        print(f"Found {len(names)} names: {names[:10]}")
        
        # Create friend entries
        for i, uid in enumerate(unique_uids[:50]):  # Limit to 50 friends
            friend = {"uid": uid}
            if i < len(names):
                friend["name"] = names[i]
            else:
                friend["name"] = f"Friend_{i+1}"
            friends.append(friend)
        
        # If no UIDs found, try to extract from binary structure
        if not friends and isinstance(data, bytes):
            # Try to parse as repeated UIDs in binary
            # Look for patterns like: \x08 + varint(UID)
            pos = 0
            while pos < len(data) - 5:
                if data[pos] == 0x08:  # Field 1, wire type 0
                    pos += 1
                    # Try to read varint
                    uid = 0
                    shift = 0
                    while pos < len(data):
                        byte_val = data[pos]
                        pos += 1
                        uid |= (byte_val & 0x7F) << shift
                        if not (byte_val & 0x80):
                            break
                        shift += 7
                    
                    if 1000000000 <= uid <= 99999999999:  # Valid UID range
                        friends.append({
                            "uid": str(uid),
                            "name": f"UID_{uid}"
                        })
                else:
                    pos += 1
        
    except Exception as e:
        print(f"Error parsing friends response: {e}")
    
    return friends

def extract_account_details(account_data):
    """Extract relevant details from account info response"""
    if "error" in account_data:
        return {"error": account_data["error"]}
    
    details = {
        "basic_info": {
            "level": account_data.get("basicInfo", {}).get("level", "Unknown"),
            "rank": account_data.get("basicInfo", {}).get("rank", "Unknown"),
            "liked": account_data.get("basicInfo", {}).get("liked", "Unknown"),
            "badge_cnt": account_data.get("basicInfo", {}).get("badgeCnt", "Unknown"),
            "title": account_data.get("basicInfo", {}).get("title", "Unknown"),
            "head_pic": account_data.get("basicInfo", {}).get("headPic", "Unknown"),
        },
        "clan_info": {
            "clan_name": account_data.get("clanBasicInfo", {}).get("clanName", "No Clan"),
            "clan_role": account_data.get("clanBasicInfo", {}).get("clanRole", "Unknown"),
        },
        "game_stats": {
            "credit_score": account_data.get("creditScoreInfo", {}).get("creditScore", "Unknown"),
        },
        "profile_info": {
            "avatar_id": account_data.get("profileInfo", {}).get("avatarId", "Unknown"),
            "signature": account_data.get("socialInfo", {}).get("signature", "No Signature"),
        },
        "pet_info": {
            "pet_id": account_data.get("petInfo", {}).get("id", "No Pet"),
        }
    }
    
    return details

# ================= API ROUTES =================

@app.route("/")
def index():
    return jsonify({
        "status": "FreeFire API is running",
        "version": "1.1",
        "endpoints": {
            "/api/friends": "GET - Get friends list with details (requires token parameter)",
            "/api/account/<uid>": "GET - Get account details",
            "/api/search": "GET - Search players by nickname",
            "/api/token/validate": "GET - Validate JWT token",
            "/api/debug/friends": "GET - Debug friends endpoint response"
        },
        "usage": {
            "/api/friends?token=YOUR_JWT_TOKEN": "Get all friends with details",
            "/api/account/1234567890": "Get account info for UID 1234567890",
            "/api/search?name=player_name": "Search players by nickname"
        }
    })

@app.route("/api/friends", methods=["GET"])
def get_friends():
    """Get friends list with detailed information"""
    token = request.args.get("token")
    
    if not token:
        return jsonify({
            "error": "Token is required",
            "usage": "/api/friends?token=YOUR_JWT_TOKEN"
        }), 400
    
    # Validate token
    is_valid, token_info = validate_token(token)
    if not is_valid:
        return jsonify({
            "error": "Invalid token",
            "details": token_info if isinstance(token_info, str) else "Invalid format"
        }), 401
    
    try:
        # Get friends with details
        friends = get_friends_with_details(token)
        
        # Get token owner info
        token_owner_uid = token_info.get("uid") if isinstance(token_info, dict) else "Unknown"
        token_owner_name = token_info.get("name", "Unknown") if isinstance(token_info, dict) else "Unknown"
        
        # Properly encode Unicode for JSON response
        token_owner_info = {}
        if token_owner_uid != "Unknown":
            account_data = get_account_info(token_owner_uid, "ind")
            token_owner_info = extract_account_details(account_data)
        
        return jsonify({
            "status": "success",
            "token_owner": {
                "uid": token_owner_uid,
                "name": token_owner_name,  # This will be properly encoded by jsonify
                "details": token_owner_info
            },
            "friends_count": len(friends),
            "friends": friends
        })
        
    except Exception as e:
        return jsonify({
            "error": "Failed to get friends list",
            "details": str(e)
        }), 500

@app.route("/api/debug/friends", methods=["GET"])
def debug_friends():
    """Debug endpoint to see raw response"""
    token = request.args.get("token")
    
    if not token:
        return jsonify({"error": "Token required"}), 400
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "UnityPlayer/2022.3.47f1",
        "ReleaseVersion": "OB51",
        "X-Unity-Version": "2022.3.47f1",
        "X-GA": "v1 1",
    }
    
    endpoint = "https://client.ind.freefiremobile.com/GetFriend"
    payload = b'\x08\x00'
    encrypted = encrypt_aes_cbc(payload)
    
    try:
        response = requests.post(
            endpoint,
            headers=headers,
            data=encrypted,
            timeout=10
        )
        
        return jsonify({
            "status_code": response.status_code,
            "content_length": len(response.content),
            "content_hex_sample": response.content[:100].hex() if response.content else "No content",
            "headers": dict(response.headers)
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/account/<uid>", methods=["GET"])
def get_account(uid):
    """Get account details by UID"""
    if not uid or not uid.isdigit():
        return jsonify({"error": "Valid UID is required"}), 400
    
    account_info = get_account_info(uid, "ind")
    
    if "error" in account_info:
        return jsonify({
            "status": "error",
            "uid": uid,
            "details": account_info
        }), 400
    
    return jsonify({
        "status": "success",
        "uid": uid,
        "region": "ind",
        "details": extract_account_details(account_info)
    })

@app.route("/api/token/validate", methods=["GET"])
def validate_token_endpoint():
    """Validate a JWT token"""
    token = request.args.get("token")
    
    if not token:
        return jsonify({"error": "Token parameter is required"}), 400
    
    is_valid, token_info = validate_token(token)
    
    if is_valid:
        return jsonify({
            "status": "valid",
            "token_info": token_info
        })
    else:
        return jsonify({
            "status": "invalid",
            "error": token_info
        }), 401

# ================= MAIN =================
if __name__ == "__main__":
    print("🚀 FreeFire API Server Starting...")
    print("📡 Endpoints:")
    print("   GET /                 - API documentation")
    print("   GET /api/friends      - Get friends list with details")
    print("   GET /api/debug/friends - Debug friends endpoint")
    print("   GET /api/account/<uid> - Get account details")
    print("   GET /api/token/validate - Validate JWT token")
    print("\n🔑 Usage:")
    print("   /api/friends?token=YOUR_JWT_TOKEN")
    print("\n🌐 Server running on http://localhost:5000")
    
    app.run(host="0.0.0.0", port=5000, debug=True)