"use strict";

const dialog = $("dialog");
const auth = $("#auth");
const profile = $("#profile");
const account = $("#account");
const notice = $("#dialog-status");
let registering = false;

function switchMode(register) {
    registering = register;
    $("#dialog-title").textContent = register ? "Регистрация" : "Вход";
    $("#auth button").textContent = register ? "Создать аккаунт" : "Войти";
    $("#switch").textContent = register ? "Уже есть аккаунт" : "Зарегистрироваться";
    auth.elements.password.autocomplete = register ? "new-password" : "current-password";
    $("#auth p").textContent = "";
}

function showProfile(user) {
    auth.hidden = Boolean(user);
    profile.hidden = !user;
    account.querySelector("span").textContent = user ? "Мои билеты" : "Войти";
    $("#tickets").replaceChildren();
    $("#email").textContent = user?.email || "";
    if (!user) return switchMode(false);
    $("#dialog-title").textContent = "Мои билеты";
    if (!user.tickets) return;
    if (!user.tickets.length) $("#tickets").textContent = "Пока нет билетов.";
    for (const ticket of user.tickets) {
        const item = document.createElement("div");
        item.className = "ticket";
        const title = document.createElement("strong");
        title.textContent = `№ ${ticket.id} · ${ticket.start} → ${ticket.finish}`;
        const date = ticket.day.split("-").reverse().join(".");
        item.append(title, document.createElement("br"), `${date}, ${ticket.departure} · Место ${ticket.seat}`,
            document.createElement("br"), `${ticket.passenger} · ${ticket.amount} ₽`);
        $("#tickets").append(item);
    }
}

async function refreshProfile() {
    notice.textContent = "";
    try {
        showProfile(await api("tickets"));
    } catch (error) {
        showProfile(null);
        if (error.status !== 401) notice.textContent = error.message;
    }
}
const ready = api("session").then(user => showProfile(user.email ? user : null))
    .catch(error => { notice.textContent = error.message; });
account.onclick = async () => {
    await ready;
    if (auth.hidden) await refreshProfile();
    dialog.showModal();
};
$("#close").onclick = () => dialog.close();
dialog.onclose = () => auth.reset();
$("#switch").onclick = () => switchMode(!registering);
$("#logout").onclick = async () => {
    try {
        await api("logout", {});
        showProfile(null);
        dialog.close();
        if (booking) booking.elements.passenger.value = "";
    } catch (error) {
        notice.textContent = error.message;
    }
};

auth.onsubmit = async event => {
    event.preventDefault();
    const {email, password} = auth.elements;
    const valid = validEmail(email);
    if (!check(password, password.value.length < 8 ? "Минимум 8 символов." : "") || !valid) return;
    const fields = {email: email.value, password: password.value};
    $("#auth button").disabled = true;
    try {
        if (registering) await api("register", fields);
        await api("login", fields);
        await refreshProfile();
        dialog.close();
        if (booking) $("#result").textContent = "Вы вошли. Подтвердите оформление билета.";
    } catch (error) {
        $("#auth p").textContent = error.message;
    } finally {
        $("#auth button").disabled = false;
    }
};

if (booking) {
    const trip = Number(booking.dataset.trip);
    const buy = $("#buy");
    const result = $("#result");
    let revision = 0;
    async function loadSeats() {
        const current = ++revision;
        chooseSeat(null);
        buy.disabled = true;
        seats.forEach(b => b.disabled = true);
        $("#free").textContent = "";
        if (!validDay()) return;
        $("#free").textContent = "Проверка мест…";
        try {
            const taken = await api(`trips/${trip}/seats?day=${day.value}`);
            if (current !== revision) return;
            for (const b of seats) b.disabled = taken.includes(Number(b.dataset.seat));
            const free = seats.length - taken.length;
            $("#free").textContent = free ? `Свободно: ${free}` : "Мест нет";
            buy.disabled = !free;
        } catch (error) {
            if (current !== revision) return;
            $("#free").textContent = "";
            check(day, error.message);
        }
    }
    day.onchange = () => { result.textContent = ""; loadSeats(); };
    loadSeats();
    booking.onsubmit = async event => {
        event.preventDefault();
        result.textContent = "";
        const input = booking.elements.passenger;
        const passenger = input.value.trim();
        const nameOK = /^[\p{L}-]+(?:\s+[\p{L}-]+)+$/u.test(passenger);
        check(input, nameOK ? "" : "Укажите имя и фамилию буквами.");
        if (!selected) $("#seat-error").textContent = "Выберите свободное место.";
        if (!validDay() || !selected || !nameOK || buy.disabled) return;
        buy.disabled = day.disabled = true;
        const data = {trip_id: trip, day: day.value, seat: selected, passenger};
        seats.forEach(b => b.disabled = true);
        try {
            const ticket = await api("tickets", data);
            result.textContent = `Билет № ${ticket.id} оформлен. Место ${data.seat}.`;
            input.value = "";
            await refreshProfile();
            dialog.showModal();
        } catch (error) {
            result.textContent = error.message;
            if (error.status === 401) {
                showProfile(null);
                dialog.showModal();
            }
        } finally {
            day.disabled = false;
            await loadSeats();
            const same = seats[data.seat - 1];
            if (input.value && !same.disabled) chooseSeat(same);
        }
    };
}
