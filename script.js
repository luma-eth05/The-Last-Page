document.addEventListener("DOMContentLoaded", function () {

    // MEMORY CARD FLIP
    const memoryCard = document.getElementById("memoryCard");

    if (memoryCard) {
        setInterval(function () {
            memoryCard.classList.toggle("flipped");
        }, 5000);
    }

    // START BUTTON
    const startButton = document.getElementById("startButton");

    if (startButton) {
        startButton.addEventListener("click", function () {
            window.location.href = "/login";
        });
    }

});

const sections = [
    {
        selector: ".welcome-section",
        theme: "home-theme",
        particle: null
    },
    {
        selector: ".about-section",
        theme: "about-theme",
        particle: "🍃"
    },
    {
        selector: ".features-section",
        theme: "features-theme",
        particle: "🌸"
    },
    {
        selector: ".final-section",
        theme: "final-theme",
        particle: "✨"
    }
];

const glow = document.createElement("div");
glow.className = "ambient-glow";
document.body.appendChild(glow);

let currentSection = "";
let particleTimer;

function createAmbientParticle(symbol) {

    const particle = document.createElement("span");

    particle.className = "ambient-particle";
    particle.textContent = symbol;

    particle.style.setProperty(
        "--start-x",
        Math.random() * 100 + "vw"
    );

    particle.style.setProperty(
        "--duration",
        (7 + Math.random() * 5) + "s"
    );

    particle.style.setProperty(
        "--particle-size",
        (14 + Math.random() * 16) + "px"
    );

    document.body.appendChild(particle);

    setTimeout(() => particle.remove(), 13000);
}

function activateSection(section) {

    if (currentSection === section.theme) return;

    currentSection = section.theme;

    document.body.classList.remove(
        ...sections.map(item => item.theme)
    );

    document.body.classList.add(section.theme);

    document.querySelectorAll(".page-section").forEach(item => {
        item.classList.remove("active");
    });

    const element = document.querySelector(section.selector);

    if (element) {
        element.classList.add("active");
    }

    clearInterval(particleTimer);

    if (section.particle) {

        particleTimer = setInterval(() => {
            createAmbientParticle(section.particle);
        }, 850);

    }
}

const sectionObserver = new IntersectionObserver(entries => {

    const visible = entries
        .filter(entry => entry.isIntersecting)
        .sort((a, b) => b.intersectionRatio - a.intersectionRatio);

    if (visible.length) {

        const section = sections.find(item =>
            visible[0].target.matches(item.selector)
        );

        if (section) activateSection(section);
    }

}, {
    threshold: [0.3, 0.5, 0.7]
});

sections.forEach(section => {

    const element = document.querySelector(section.selector);

    if (element) {
        sectionObserver.observe(element);
    }

});

