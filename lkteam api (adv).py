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

REGIONS = {
    "me": {
        "host": "clientbp.ggblueshark.com",
        "uid": "4248732066",
        "password": "PRINCELK_T53JPVBA5VJ",
        "api_region": "ME"
    },
    "ind": {
        "host": "client.ind.freefiremobile.com",
        "uid": "4239681147",
        "password": "LKTEAM-4TBHPRUEX",
        "api_region": "IND"
    },
    "us": {
        "host": "client.us.freefiremobile.com",
        "uid": "4239612775",
        "password": "LKTEAM-QNPSXVHF7",
        "api_region": "US"
    }
}

def encrypt_payload(data: bytes) -> bytes:
    padded_data = pad(data, AES.block_size)
    cipher = AES.new(KEY, AES.MODE_CBC, IV)
    return cipher.encrypt(padded_data)

def get_token(uid, password):
    token_url = f"https://jwt-gen-api-v2.onrender.com/token?uid={uid}&password={password}"
    try:
        r = requests.get(token_url)
        r.raise_for_status()
        return r.json().get("token", "")
    except Exception as e:
        print(f"Token error: {e}")
        return ""

def get_account_info(uid, region):
    url = f"https://info-ob49.vercel.app/api/account/?uid={uid}&region={region}"
    try:
        r = requests.get(url)
        if r.status_code == 200:
            return r.json()
        return {"error": f"Failed to fetch account info for {uid}"}
    except Exception as e:
        return {"error": str(e)}

@app.route("/search", methods=["GET"])
def search_player():
    nickname = request.args.get("name")
    region = request.args.get("region", "us").lower()

    if not nickname:
        return jsonify({"error": "Missing 'name' parameter"}), 400
    if region not in REGIONS:
        return jsonify({"error": "Invalid region. Use asia, india, or us"}), 400

    config = REGIONS[region]
    uid, password, host, api_region = config["uid"], config["password"], config["host"], config["api_region"]

    token = get_token(uid, password)
    if not token:
        return jsonify({"error": "Failed to get JWT token"}), 401

    headers = {
        "Host": host,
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
        url = f"https://{host}/FuzzySearchAccountByName"
        res = requests.post(url, data=encrypted_data, headers=headers, verify=False)

        if res.status_code != 200 or not res.content:
            return jsonify({"error": f"Request failed", "status": res.status_code}), res.status_code

        response_proto = search_account_rsp_pb2.SCFuzzySearchAccountByNameRsp()
        response_proto.ParseFromString(res.content)

        if not response_proto.accounts:
            return jsonify({"region": region, "result": []})

        styled_results = []
        for acc in response_proto.accounts:
            account_data = get_account_info(acc.account_id, api_region)

            styled_results.append({
                "basic": {
                    "nickname": acc.nickname.replace("\n", "").replace("\t", " "),
                    "account_id": acc.account_id,
                    "region": api_region
                },
                "details": {
                    "level": account_data.get("basicInfo", {}).get("level"),
                    "rank": account_data.get("basicInfo", {}).get("rank"),
                    "liked": account_data.get("basicInfo", {}).get("liked"),
                    "badgeCnt": account_data.get("basicInfo", {}).get("badgeCnt"),
                    "title": account_data.get("basicInfo", {}).get("title"),
                    "clan": account_data.get("clanBasicInfo", {}).get("clanName"),
                    "pet": account_data.get("petInfo", {}).get("id"),
                    "creditScore": account_data.get("creditScoreInfo", {}).get("creditScore"),
                    "signature": account_data.get("socialInfo", {}).get("signature"),
                    "avatarId": account_data.get("profileInfo", {}).get("avatarId"),
                    "headPic": account_data.get("basicInfo", {}).get("headPic")
                }
            })

        return jsonify({
            "region": region,
            "accounts_found": len(styled_results),
            "result": styled_results
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)
    
"""This is a more full version of the API, you can add more regions Easily
================================================================================================
LK-TEAM LICENSE
This source was created and released by LK-TEAM.
Any attempt to modify, resell, re-upload, or redistribute our work without giving proper credit is strictly forbidden.

We share our work for free, so if you try to profit from what’s freely available, you’re not only breaking our license —you’re showing total disrespect to the community and to those who actually create.

If we catch you doing it, we will expose you instantly, everywhere, and your name will be permanently attached to that action. Don’t test us.

Be respectful, keep credits, and don’t ruin what others build. LK-TEAM stands for loyalty, knowledge, and respect —and we protect our work seriously.

Violation of this license may lead to removal of your content, blacklisting, and public exposure.
You’ve been warned.
"""