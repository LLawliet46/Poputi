"use strict";

const $ = selector => document.querySelector(selector);
const server = document.body.dataset.level === "3";
const params = new URLSearchParams(location.search);
const moscow = offset => new Date(Date.now() + 3600000 * (3 + 24 * offset)).toISOString();
const dayAt = offset => moscow(offset).slice(0, 10);
const day = $('input[name="day"]');
if (day) {
    day.min = dayAt(0);
    day.max = dayAt(90);
    day.defaultValue = dayAt(1);
    day.value = params.get("day") || day.defaultValue;
}

function check(input, message) {
    const error = input.parentElement.querySelector(".error");
    error.id = input.form.id + "-" + input.name;
    error.textContent = message;
    input.setAttribute("aria-describedby", error.id);
    input.setAttribute("aria-invalid", String(Boolean(message)));
    return !message;
}

function validDay() {
    return check(day, day.value >= dayAt(0) && day.value <= dayAt(90)
        ? "" : "Выберите дату от сегодня до 90 дней вперёд.");
}

function validCities(form, required) {
    const {start, finish} = form.elements;
    const first = check(start, required && !start.value ? "Выберите город отправления." : "");
    const second = check(finish, required && !finish.value ? "Выберите город прибытия."
        : finish.value && finish.value === start.value ? "Города должны различаться." : "");
    return first && second;
}

function validEmail(input) {
    return check(input, /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(input.value) && input.validity.valid
        ? "" : "Укажите почту в формате name@example.ru.");
}

const search = $("#search");
if (search) {
    $(".swap").onclick = () => {
        const {start, finish} = search.elements;
        [start.value, finish.value] = [finish.value, start.value];
        validCities(search, false);
    };
    search.onsubmit = event => {
        const citiesOK = validCities(search, true);
        if (!validDay() || !citiesOK) event.preventDefault();
    };
}

const filters = $("#filters");
if (filters) {
    const {start, finish, sort} = filters.elements;
    start.value = params.get("start") || "";
    finish.value = params.get("finish") || "";
    const cards = Array.from(document.querySelectorAll(".cards article"));
    function updateList() {
        const key = sort.value;
        const valid = validCities(filters, false) && validDay();
        const ordered = [...cards];
        if (key) ordered.sort((a, b) => key === "time"
            ? a.dataset.time.localeCompare(b.dataset.time)
            : Number(a.dataset[key]) - Number(b.dataset[key]));
        let count = 0;
        for (const card of ordered) {
            const route = card.dataset;
            card.hidden = !valid || (start.value && route.start !== start.value)
                || (finish.value && route.finish !== finish.value)
                || (day.value === dayAt(0) && route.time <= moscow(0).slice(11, 16));
            const link = card.querySelector("a");
            const target = new URL(link.href);
            target.searchParams.set("day", day.value);
            link.href = target;
            $(".cards").append(card);
            if (!card.hidden) count++;
        }
        $("#count").textContent = `Рейсов: ${count}`;
        $("#empty").hidden = !valid || count > 0;
    }
    filters.onchange = updateList;
    filters.onsubmit = event => { event.preventDefault(); updateList(); };
    filters.onreset = () => setTimeout(updateList, 0);
    updateList();
}

const weather = $(".weather");
if (weather) {
    const refresh = weather.querySelector("button");
    const status = weather.querySelector("[role=status]");
    async function loadWeather() {
        status.textContent = "Загружаем погоду…";
        refresh.disabled = true;
        const query = new URLSearchParams({
            latitude: weather.dataset.lat, longitude: weather.dataset.lon,
            current: "temperature_2m,wind_speed_10m", wind_speed_unit: "ms"
        });
        try {
            const response = await fetch("https://api.open-meteo.com/v1/forecast?" + query,
                {signal: AbortSignal.timeout(9000), cache: "no-store"});
            if (!response.ok) throw new Error();
            const {current} = await response.json();
            const temp = current.temperature_2m;
            const wind = current.wind_speed_10m;
            if (!Number.isFinite(temp) || !Number.isFinite(wind)) throw new Error();
            status.textContent = `${temp} °C, ветер ${wind} м/с`;
        } catch {
            status.textContent = "Погода недоступна. Проверьте сеть и повторите запрос.";
        } finally {
            refresh.disabled = false;
        }
    }
    refresh.onclick = loadWeather;
    loadWeather();
    $("#schedule").onsubmit = event => { if (!validDay()) event.preventDefault(); };
}

async function api(path, data) {
    const options = data ? {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(data)} : {};
    let response;
    try {
        response = await fetch("/api/" + path, {...options, cache: "no-store", signal: AbortSignal.timeout(12000)});
    } catch {
        throw new Error("Нет связи с сервером. Проверьте подключение.");
    }
    if (!response.ok) {
        const error = new Error((await response.json()).detail || "Ошибка сервера.");
        error.status = response.status;
        throw error;
    }
    return response.json();
}

const contact = $("#contact");
if (contact) contact.onsubmit = async event => {
    event.preventDefault();
    const {sender, email, message} = contact.elements;
    const result = $("#result");
    result.textContent = "";
    const rules = [
        check(sender, sender.value.trim().length < 2 ? "Введите не менее двух символов." : ""),
        validEmail(email),
        check(message, message.value.trim().length < 10 ? "Напишите не менее 10 символов." : "")
    ];
    if (!rules.every(Boolean)) return;
    if (!server) {
        result.textContent = "Поля заполнены верно. Для отправки требуется подключение к серверу.";
        return;
    }
    const button = contact.querySelector("button");
    button.disabled = true;
    try {
        const saved = await api("feedback", Object.fromEntries(new FormData(contact)));
        result.textContent = `Спасибо! Обращение № ${saved.id} сохранено.`;
        contact.reset();
    } catch (error) {
        result.textContent = error.message;
    } finally {
        button.disabled = false;
    }
};

const booking = $("#booking");
const seats = document.querySelectorAll("[data-seat]");
let selected = null;
function chooseSeat(button) {
    selected = button ? Number(button.dataset.seat) : null;
    for (const seat of seats) seat.setAttribute("aria-pressed", String(seat === button));
    $("#selected").textContent = selected ? `Место № ${selected}` : "Место не выбрано";
    $("#seat-error").textContent = "";
}
for (const seat of seats) seat.onclick = () => chooseSeat(seat);
if (booking && !server) {
    booking.onsubmit = event => event.preventDefault();
    $("#buy").onclick = () => {
        $("#result").textContent = "Для оформления билета требуется подключение к серверу.";
    };
}
