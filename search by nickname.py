from flask import Flask, request, jsonify
import requests
import search_account_req_pb2
import search_account_rsp_pb2
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import warnings

app = Flask(__name__)

KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])

# Guest credentials
UID = ""
PASSWORD = ""

def encrypt_payload(data: bytes) -> bytes:
    padded_data = pad(data, AES.block_size)
    cipher = AES.new(KEY, AES.MODE_CBC, IV)
    return cipher.encrypt(padded_data)

def lkteamgentkn():
    token_url = f"https://jwt-gen-api-v2.onrender.com/token?uid={UID}&password={PASSWORD}"
    try:
        response = requests.get(token_url)
        response.raise_for_status()
        return response.json().get("token", "")
    except Exception as e:
        print(f"Error getting token: {e}")
        return ""

@app.route("/search", methods=["GET"])
def search_player():
    nickname = request.args.get("name")
    if not nickname:
        return jsonify({"error": "Missing 'name' query parameter"}), 400

    token = lkteamgentkn()
    if not token:
        return jsonify({"error": "Failed to fetch JWT token"}), 401

    headers = {
        "Host": "client.us.freefiremobile.com",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Expect": "100-continue",
        "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 10; ANE-TL00 Build/QD4A.200805.003)",
        "Authorization": f"Bearer {token}",
        "X-Unity-Version": "2018.4.11f1",
        "X-GA": "v1 1",
        "ReleaseVersion": "OB51",
        "Content-Type": "application/octet-stream"
    }

    req_proto = search_account_req_pb2.CSFuzzySearchAccountByNameReq()
    req_proto.nickname = nickname
    encrypted_data = encrypt_payload(req_proto.SerializeToString())

    try:
        warnings.filterwarnings("ignore", message="Unverified HTTPS request")
        url = "https://client.us.freefiremobile.com/FuzzySearchAccountByName" ##Change this depends on the region you are or want it to work.
        res = requests.post(url, data=encrypted_data, headers=headers, verify=False)

        if res.status_code != 200 or not res.content:
            return jsonify({"error": "Request failed", "status": res.status_code}), res.status_code

        response_proto = search_account_rsp_pb2.SCFuzzySearchAccountByNameRsp()
        response_proto.ParseFromString(res.content)

        if not response_proto.accounts:
            return jsonify({"result": []})

        result = []
        for acc in response_proto.accounts:
            result.append({
                "nickname": acc.nickname,
                "account_id": acc.account_id
            })

        return jsonify({"result": result})

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True)
    
    
"""LK-TEAM LICENSE
This source was created and released by LK-TEAM.
Any attempt to modify, resell, re-upload, or redistribute our work without giving proper credit is strictly forbidden.

We share our work for free, so if you try to profit from what’s freely available, you’re not only breaking our license —you’re showing total disrespect to the community and to those who actually create.

If we catch you doing it, we will expose you instantly, everywhere, and your name will be permanently attached to that action. Don’t test us.

Be respectful, keep credits, and don’t ruin what others build. LK-TEAM stands for loyalty, knowledge, and respect —and we protect our work seriously.

Violation of this license may lead to removal of your content, blacklisting, and public exposure.
You’ve been warned."""'