'use strict';

document.addEventListener('DOMContentLoaded', function() {
    Auth.redirectIfNotLoggedIn();

    var loadingEl = document.getElementById('loadingIndicator');
    var totalLessonsEl = document.getElementById('totalLessons');
    var totalExercisesEl = document.getElementById('totalExercises');
    var totalQueriesEl = document.getElementById('totalQueries');
    var currentStreakEl = document.getElementById('currentStreak');
    var achievementsContainer = document.getElementById('badgeGrid');
    var activityTimeline = document.getElementById('progressActivityList');

    var lessonsChart = null;
    var skillsChart = null;
    var lessonHistoryCache = null;
    var skillScoresCache = null;

    if (loadingEl) loadingEl.style.display = 'block';

    loadProgressData();

    // Re-paint the charts when the light/dark theme changes.
    document.addEventListener('themechange', function () {
        if (lessonHistoryCache) renderLessonsChart(lessonHistoryCache);
        if (skillScoresCache) renderSkillsChart(skillScoresCache);
    });

    function chartTheme() {
        var light = window.AtelierTheme && window.AtelierTheme.get() === 'light';
        return light ? {
            gradientTop: '#14140F',
            gradientBottom: 'rgba(20, 20, 15, 0.18)',
            border: 'rgba(20, 20, 15, 0.45)',
            tick: 'rgba(20, 20, 15, 0.55)',
            grid: 'rgba(20, 20, 15, 0.08)',
            colors: ['#14140F', '#4A4A3E', '#2C63B8', '#B4697F', '#8B877C'],
            doughnutBorder: '#FFFFFF',
            legend: 'rgba(20, 20, 15, 0.65)'
        } : {
            gradientTop: '#FFFFFF',
            gradientBottom: 'rgba(255, 255, 255, 0.18)',
            border: 'rgba(255, 255, 255, 0.55)',
            tick: 'rgba(255, 255, 255, 0.45)',
            grid: 'rgba(255, 255, 255, 0.06)',
            colors: ['#FFFFFF', '#C9D4E8', '#8BB8FF', '#E0B4C8', '#A0A0A0'],
            doughnutBorder: '#0E0E17',
            legend: 'rgba(255, 255, 255, 0.6)'
        };
    }

    async function loadProgressData() {
        try {
            var [dashboard, achievements] = await Promise.all([
                API.getDashboard(),
                API.getAchievements()
            ]);

            if (loadingEl) loadingEl.style.display = 'none';

            renderStats(dashboard.stats || {});
            renderLessonsChart(dashboard.lesson_history || generateSampleWeeklyData());
            renderSkillsChart(dashboard.skill_scores || {});
            renderAchievements(achievements || []);
            renderActivityTimeline(dashboard.recent_activity || []);
        } catch (err) {
            if (loadingEl) loadingEl.style.display = 'none';
            UI.showToast('Failed to load progress data.', 'error');
        }
    }

    function renderStats(stats) {
        if (totalLessonsEl) totalLessonsEl.textContent = stats.total_lessons_completed ?? stats.lessons_completed ?? 0;
        if (totalExercisesEl) totalExercisesEl.textContent = stats.total_exercises_done ?? stats.exercises_done ?? 0;
        if (totalQueriesEl) totalQueriesEl.textContent = stats.total_mentor_queries ?? stats.mentor_queries ?? 0;
        if (currentStreakEl) currentStreakEl.textContent = stats.streak_days ?? 0;
    }

    function renderLessonsChart(lessonHistory) {
        var canvas = document.getElementById('lessonsChart');
        if (!canvas || typeof Chart === 'undefined') return;

        lessonHistoryCache = lessonHistory;
        if (lessonsChart) { lessonsChart.destroy(); lessonsChart = null; }

        var theme = chartTheme();
        var ctx = canvas.getContext('2d');

        var labels = lessonHistory.labels || ['Week 1', 'Week 2', 'Week 3', 'Week 4'];
        var data = lessonHistory.data || [2, 3, 5, 4];

        var gradient = ctx.createLinearGradient(0, 0, 0, 200);
        gradient.addColorStop(0, theme.gradientTop);
        gradient.addColorStop(1, theme.gradientBottom);

        lessonsChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Lessons Completed',
                    data: data,
                    backgroundColor: gradient,
                    borderColor: theme.border,
                    borderWidth: 1,
                    borderRadius: 4,
                    barPercentage: 0.6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false }
                },
                scales: {
                    x: {
                        ticks: { color: theme.tick },
                        grid: { color: theme.grid }
                    },
                    y: {
                        beginAtZero: true,
                        ticks: { stepSize: 1, color: theme.tick },
                        grid: { color: theme.grid }
                    }
                }
            }
        });
    }

    function renderSkillsChart(skillScores) {
        var canvas = document.getElementById('skillsChart');
        if (!canvas || typeof Chart === 'undefined') return;

        skillScoresCache = skillScores;
        if (skillsChart) { skillsChart.destroy(); skillsChart = null; }

        var theme = chartTheme();
        var ctx = canvas.getContext('2d');

        var defaultLabels = ['Perspective', 'Shading', 'Anatomy', 'Line Control', 'Composition'];

        var labels = defaultLabels;
        var data = defaultLabels.map(function(skill) {
            return skillScores[skill.toLowerCase().replace(' ', '_')] ||
                   skillScores[skill] ||
                   Math.floor(Math.random() * 40) + 30;
        });

        skillsChart = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: labels,
                datasets: [{
                    data: data,
                    backgroundColor: theme.colors,
                    borderWidth: 2,
                    borderColor: theme.doughnutBorder
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            color: theme.legend,
                            padding: 12
                        }
                    }
                },
                cutout: '60%'
            }
        });
    }

    function renderAchievements(achievements) {
        if (!achievementsContainer) return;
        if (!achievements || achievements.length === 0) {
            achievementsContainer.innerHTML = '<p class="empty-state">No achievements yet. Start learning to earn badges!</p>';
            return;
        }

        achievementsContainer.innerHTML = achievements.map(function(ach) {
            var unlocked = ach.unlocked || ach.status === 'unlocked';
            var filterStyle = unlocked ? '' : 'style="filter: grayscale(1); opacity: 0.5;"';
            var icon = ach.icon || '';
            var iconHtml = icon.indexOf('fa-') === 0
                ? '<i class="fas ' + icon + '"></i>'
                : (icon || '&#9733;');
            return '<div class="achievement-badge" ' + filterStyle + '>' +
                '<div class="achievement-badge__icon">' + iconHtml + '</div>' +
                '<div class="achievement-name">' + UI.escapeHtml(ach.title || ach.name || 'Achievement') + '</div>' +
                '<div class="achievement-description">' + UI.escapeHtml(ach.description || '') + '</div>' +
                '</div>';
        }).join('');
    }

    function renderActivityTimeline(activities) {
        if (!activityTimeline) return;
        if (!activities || activities.length === 0) {
            activityTimeline.innerHTML = '<p class="empty-state">No recent activity.</p>';
            return;
        }

        activityTimeline.innerHTML = activities.slice(0, 10).map(function(act) {
            return '<div class="timeline-item">' +
                '<div class="timeline-item__dot"></div>' +
                '<div class="timeline-item__content">' +
                '<p>' + UI.escapeHtml(act.description || '') + '</p>' +
                '<span class="timeline-item__time">' + UI.formatDate(act.created_at) + '</span>' +
                '</div>' +
                '</div>';
        }).join('');
    }

    function generateSampleWeeklyData() {
        return {
            labels: ['Week 1', 'Week 2', 'Week 3', 'Week 4'],
            data: [0, 0, 0, 0]
        };
    }
});