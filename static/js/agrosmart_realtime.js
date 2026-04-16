const AgroSmart = {
    weather: {
        load: async function (district) {
            try {
                const response = await fetch(`/api/weather/${district}`);
                const data = await response.json();

                // Fill elements with data-weather attributes
                document.querySelectorAll('[data-weather]').forEach(el => {
                    const type = el.getAttribute('data-weather');
                    if (data[type] !== undefined) {
                        el.textContent = data[type];
                    }
                });

                // Add live-badge to required elements
                document.querySelectorAll('[data-weather-badge]').forEach(el => {
                    el.classList.add('live-badge');
                });

                // Fill forecast
                const tbody = document.getElementById('weather-forecast-tbody');
                if (tbody && data.forecast_rain) {
                    tbody.innerHTML = '';
                    let rainTomorrow = 0;
                    data.forecast_rain.forEach((day, index) => {
                        if (index === 1) rainTomorrow = day.rain;
                        const row = document.createElement('tr');
                        row.innerHTML = `
                            <td>${day.date}</td>
                            <td>${day.rain}</td>
                            <td>${day.prob}%</td>
                            <td>${day.max_t}°C</td>
                        `;
                        tbody.appendChild(row);
                    });

                    // Rain alert
                    const alertEl = document.getElementById('rain-alert-banner');
                    if (alertEl) {
                        if (rainTomorrow > 5) {
                            alertEl.style.display = 'block';
                            alertEl.innerHTML = `<strong>Attention!</strong> Moderate to heavy rain (${rainTomorrow}mm) expected tomorrow. Pls avoid spraying fertilizers/chemicals.`;
                        } else {
                            alertEl.style.display = 'none';
                        }
                    }
                }
            } catch (error) {
                console.error("Error loading weather:", error);
            }
        },
        startAutoRefresh: function (district, intervalMs = 600000) {
            this.load(district);
            setInterval(() => this.load(district), intervalMs);
        }
    },
    price: {
        loadSingle: async function (crop, district) {
            try {
                const response = await fetch(`/api/price/live?crop=${encodeURIComponent(crop)}&district=${encodeURIComponent(district)}`);
                const data = await response.json();
                const displayEl = document.getElementById('live-price-display');
                const tsEl = document.getElementById('live-price-ts');
                if (displayEl) displayEl.innerHTML = `₹ ${data.price} <small class="fs-4 text-muted">/ kg</small>`;
                if (tsEl) tsEl.textContent = "Last updated: " + new Date(data.timestamp).toLocaleTimeString();
            } catch (error) {
                console.error("Error loading live price:", error);
            }
        },
        loadMandiTable: async function (crop) {
            const loader = document.getElementById('mandi-table-loader');
            const tbody = document.getElementById('mandi-table-body');
            if (loader) loader.style.display = 'block';
            if (tbody) tbody.innerHTML = '';

            try {
                const response = await fetch(`/api/price/mandi_table?crop=${encodeURIComponent(crop)}`);
                const data = await response.json();

                if (loader) loader.style.display = 'none';
                if (tbody && data.table) {
                    data.table.forEach((row, index) => {
                        const tr = document.createElement('tr');
                        if (index === 0) tr.classList.add('best-mandi');
                        let trendClass = '';
                        if (row.trend === '▲') trendClass = 'text-success';
                        else if (row.trend === '▼') trendClass = 'text-danger';

                        tr.innerHTML = `
                            <td>${row.district}</td>
                            <td>₹${row.price}</td>
                            <td class="${trendClass}">${row.trend}</td>
                        `;
                        tbody.appendChild(tr);
                    });
                }
            } catch (error) {
                console.error("Error loading mandi table:", error);
                if (loader) loader.style.display = 'none';
            }
        }
    },
    push: {
        firebaseConfig: null,
        init: function (config) {
            this.firebaseConfig = config;

            const script1 = document.createElement('script');
            script1.src = "https://www.gstatic.com/firebasejs/9.22.2/firebase-app-compat.js";
            document.head.appendChild(script1);

            script1.onload = () => {
                const script2 = document.createElement('script');
                script2.src = "https://www.gstatic.com/firebasejs/9.22.2/firebase-messaging-compat.js";
                document.head.appendChild(script2);

                script2.onload = () => {
                    firebase.initializeApp(this.firebaseConfig);
                    const messaging = firebase.messaging();

                    Notification.requestPermission().then((permission) => {
                        if (permission === 'granted') {
                            messaging.getToken({ vapidKey: config.vapidKey }).then((currentToken) => {
                                if (currentToken) {
                                    fetch('/api/push/register', {
                                        method: 'POST',
                                        headers: { 'Content-Type': 'application/json' },
                                        body: JSON.stringify({ token: currentToken })
                                    });
                                }
                            }).catch(console.error);
                        }
                    });

                    messaging.onMessage((payload) => {
                        let toast = document.getElementById('agrosmart-push-toast');
                        if (!toast) {
                            toast = document.createElement('div');
                            toast.id = 'agrosmart-push-toast';
                            toast.style.cssText = 'position: fixed; top: 20px; right: 20px; z-index: 9999; background: white; padding: 15px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); border-left: 4px solid #2e7d32;';
                            document.body.appendChild(toast);
                        }
                        toast.innerHTML = `<strong>${payload.notification.title}</strong><br>${payload.notification.body}`;
                        setTimeout(() => toast.remove(), 5000);
                    });
                };
            };
        },
        test: function () {
            fetch('/api/push/test', { method: 'POST' })
                .then(r => r.json())
                .then(d => alert("Push sent: " + d.sent));
        }
    },

    lang: {
        current: localStorage.getItem('agrosmart_lang') || 'en',
        toggle: function () {
            this.current = this.current === 'en' ? 'ta' : 'en';
            localStorage.setItem('agrosmart_lang', this.current);
            this.apply();
        },
        apply: function () {
            document.querySelectorAll('[data-en][data-ta]').forEach(el => {
                el.textContent = el.getAttribute(`data-${this.current}`);
            });
            const btn = document.getElementById('lang-toggle-btn');
            if (btn) {
                btn.textContent = this.current === 'en' ? '🌐 தமிழ்' : '🌐 English';
            }
        },
        addToggleButton: function () {
            const btn = document.createElement('button');
            btn.id = 'lang-toggle-btn';
            btn.className = 'btn btn-outline-secondary btn-sm';
            btn.style.cssText = 'position: fixed; bottom: 20px; left: 20px; z-index: 1000;';
            btn.textContent = this.current === 'en' ? '🌐 தமிழ்' : '🌐 English';
            btn.onclick = () => this.toggle();
            document.body.appendChild(btn);
            this.apply();
        }
    }
};

document.addEventListener('DOMContentLoaded', () => {
    AgroSmart.lang.addToggleButton();

    const path = window.location.pathname;
    const lang = AgroSmart.lang.current === 'ta' ? 'ta-IN' : 'en-IN';

    if (path.includes('/crop')) {
        const districtSelect = document.querySelector('form#crop-form select[name="district"]');
        if (districtSelect) {
            districtSelect.addEventListener('change', (e) => {
                AgroSmart.weather.load(e.target.value);
            });
            if (districtSelect.value) {
                AgroSmart.weather.load(districtSelect.value);
            }
        }
    }

    if (path.includes('/price')) {
        const cropSelect = document.querySelector('form#price-form select[name="crop"]');
        const districtSelect = document.querySelector('form#price-form select[name="location"]');
        const updatePrices = () => {
            if (cropSelect && cropSelect.value) {
                AgroSmart.price.loadMandiTable(cropSelect.value);
                if (districtSelect && districtSelect.value) {
                    AgroSmart.price.loadSingle(cropSelect.value, districtSelect.value);
                }
            }
        };
        if (cropSelect) cropSelect.addEventListener('change', updatePrices);
        if (districtSelect) districtSelect.addEventListener('change', updatePrices);
    }

    if (path.includes('/irrigation')) {
        const districtSelect = document.querySelector('form#irrigation-form select[name="district"]');
        if (districtSelect) {
            districtSelect.addEventListener('change', (e) => {
                AgroSmart.weather.load(e.target.value);
            });
        }
    }
});
