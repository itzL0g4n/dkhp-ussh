(function() {
    console.clear();
    console.log("%c SCRIPT SĂN ID ĐỢT ĐĂNG KÝ", "font-size:16px; color: #00ff00; font-weight:bold; background: #222; padding: 5px;");

    // Hàm tạo thông báo nổi bật trên màn hình
    function showToast(id, namHoc, hocKy) {
        const div = document.createElement("div");
        div.style.cssText = `
            position: fixed; top: 20px; right: 20px;
            background: #e74c3c; color: #fff;
            padding: 15px 25px; font-size: 16px; font-weight: bold;
            z-index: 999999; border-radius: 8px; box-shadow: 0 4px 15px rgba(0,0,0,0.4);
            font-family: Arial, sans-serif;
            border: 2px solid #fff;
        `;
        div.innerHTML = `TÌM THẤY CONFIG ID: <span style="color:#ffeaa7; font-size:24px;">${id}</span><br>
                         <span style="font-size:14px; font-weight:normal;">Năm học: ${namHoc} | Học kỳ: ${hocKy}</span>`;
        document.body.appendChild(div);
        
        // Tự biến mất sau 10 giây
        setTimeout(() => {
            div.style.opacity = '0';
            div.style.transition = 'opacity 0.5s ease';
            setTimeout(() => div.remove(), 500);
        }, 10000);
    }

    // Hàm đệ quy săn lùng biến idDot trong mớ hỗn độn JSON
    function extractConfig(data) {
        try {
            if (typeof data === 'string') data = JSON.parse(data);
            
            if (Array.isArray(data)) {
                for (let item of data) extractConfig(item);
                return;
            }

            if (typeof data === 'object' && data !== null) {
                let idDot = null;
                let namHoc = "Chưa rõ";
                let hocKy = "Chưa rõ";

                // Bắt đúng cấu trúc trường bạn vừa đổi
                if (data.items && Array.isArray(data.items) && data.items[0] && data.items[0].idDot) {
                    idDot = data.items[0].idDot;
                } else if (data.idDot) {
                    idDot = data.idDot;
                }

                // Lấy kèm thông tin học kỳ để check cho chắc
                if (data.semester) {
                    namHoc = data.semester.namHoc || namHoc;
                    hocKy = data.semester.hocKy || hocKy;
                }

                // Nếu tóm được ID thì in ra Log và bật Toast
                if (idDot) {
                    console.log(`%c[CÓ ID ĐỢT] 👉 ${idDot} 👈 | ${namHoc} - HK${hocKy}`, "color: yellow; font-size: 16px; font-weight: bold; background: blue; padding: 5px;");
                    showToast(idDot, namHoc, hocKy);
                }

                for (let key in data) {
                    extractConfig(data[key]);
                }
            }
        } catch (e) { 
            // Bỏ qua các chuỗi không phải JSON
        }
    }

    // Gắn "rệp nghe lén" vào FETCH API
    const originalFetch = window.fetch;
    window.fetch = async (...args) => {
        const response = await originalFetch(...args);
        const clone = response.clone();
        clone.text().then(text => extractConfig(text));
        
        if (args[1] && args[1].body) extractConfig(args[1].body);
        return response;
    };

    // Gắn "rệp nghe lén" vào XHR API (Ajax cũ)
    const originalSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function(body) {
        this.addEventListener('load', function() {
            extractConfig(this.responseText);
        });
        if (body) extractConfig(body);
        return originalSend.apply(this, arguments);
    };
    
    console.log("Hãy bấm F5 hoặc thao tác chọn đợt đăng ký trên web!");
})();