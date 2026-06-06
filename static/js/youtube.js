let youtubeChart = null;

async function analyzeYouTube() {

    const url = document.getElementById('youtubeUrl').value;

    if (!url) {
        alert("Enter YouTube URL");
        return;
    }

    try {

        const response = await fetch('/api/analyze-youtube', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                url: url
            })
        });

        const data = await response.json();

        if (data.error) {
            alert(data.error);
            return;
        }

        document.getElementById('resultsArea').classList.remove('hidden');

        const totalComments = data.total_comments || 0;
        const positivePct = data.positive_pct || 0;
        const negativePct = data.negative_pct || 0;
        const neutralPct = data.neutral_pct || 0;

        document.getElementById('totalComments').innerText = totalComments;
        document.getElementById('positiveScore').innerText = positivePct + "%";
        document.getElementById('negativeScore').innerText = negativePct + "%";
        document.getElementById('neutralScore').innerText = neutralPct + "%";

        if (document.getElementById('videoThumbnail')) {
            document.getElementById('videoThumbnail').src = data.thumbnail || "";
        }

        if (document.getElementById('videoTitle')) {
            document.getElementById('videoTitle').innerText = data.title || "YouTube Video";
        }

        if (document.getElementById('channelName')) {
            document.getElementById('channelName').innerText =
                "📺 " + (data.channel || "Unknown Channel");
        }

        if (document.getElementById('videoStats')) {
            document.getElementById('videoStats').innerHTML =
                `
                👀 ${(data.views || 0).toLocaleString()} Views
                &nbsp;&nbsp;•&nbsp;&nbsp;
                👍 ${(data.likes || 0).toLocaleString()} Likes
                `;
        }

        let summary = "😐 Audience reaction appears mostly neutral.";

        if (positivePct > negativePct && positivePct > neutralPct) {
            summary =
                "😊 Audience reaction is mostly positive. Viewers appreciate the content and engagement levels are healthy.";
        }
        else if (negativePct > positivePct && negativePct > neutralPct) {
            summary =
                "😡 Audience reaction is mostly negative. Several viewers expressed concerns or criticism.";
        }
        else if (neutralPct >= positivePct && neutralPct >= negativePct) {
            summary =
                "😐 Audience reaction is mostly neutral. Viewers are watching and commenting without strong emotional polarity.";
        }

        const summaryBox = document.getElementById('aiSummary');

        if (summaryBox) {
            summaryBox.innerText = summary;
        }

        const keywordCloud = document.getElementById('keywordCloud');

        if (keywordCloud) {
            keywordCloud.innerHTML = '';

            (data.keywords || []).forEach(word => {
                keywordCloud.innerHTML += `
                <span class="keyword-chip">
                    ${word}
                </span>
                `;
            });
        }

        const positiveBox = document.getElementById('positiveComments');

        if (positiveBox) {
            positiveBox.innerHTML = '';

            (data.comments || [])
                .filter(c => c.sentiment === 'positive')
                .slice(0, 5)
                .forEach(c => {
                    positiveBox.innerHTML += `
                    <div class="comment-box positive">
                        ${c.text}
                    </div>
                    `;
                });
        }

        const negativeBox = document.getElementById('negativeComments');

        if (negativeBox) {
            negativeBox.innerHTML = '';

            (data.comments || [])
                .filter(c => c.sentiment === 'negative')
                .slice(0, 5)
                .forEach(c => {
                    negativeBox.innerHTML += `
                    <div class="comment-box negative">
                        ${c.text}
                    </div>
                    `;
                });
        }

        const commentsBody = document.getElementById('commentsBody');

        if (commentsBody) {
            commentsBody.innerHTML = '';

            (data.comments || [])
                .slice(0, 20)
                .forEach(comment => {

                    let badgeClass = "comment-neutral";

                    if (comment.sentiment === "positive") {
                        badgeClass = "comment-positive";
                    }

                    if (comment.sentiment === "negative") {
                        badgeClass = "comment-negative";
                    }

                    commentsBody.innerHTML += `
                    <tr>
                        <td>${comment.text}</td>
                        <td class="${badgeClass}">
                            ${comment.sentiment}
                        </td>
                        <td>
                            ${comment.score}
                        </td>
                    </tr>
                    `;
                });
        }

        updateMiniAnalytics(totalComments, positivePct, negativePct, neutralPct);
        renderSentimentDonut(totalComments, positivePct, negativePct, neutralPct);

    }
    catch (error) {

        console.error(error);

        alert("Failed to analyze video.");

    }

}


function updateMiniAnalytics(total, positive, negative, neutral) {

    if (document.getElementById('totalCommentsCircle')) {
        document.getElementById('totalCommentsCircle').innerText = total;
    }

    if (document.getElementById('positiveMini')) {
        document.getElementById('positiveMini').innerText = positive + "%";
    }

    if (document.getElementById('negativeMini')) {
        document.getElementById('negativeMini').innerText = negative + "%";
    }

    if (document.getElementById('neutralMini')) {
        document.getElementById('neutralMini').innerText = neutral + "%";
    }

    if (document.getElementById('posBar')) {
        document.getElementById('posBar').style.width = positive + "%";
    }

    if (document.getElementById('negBar')) {
        document.getElementById('negBar').style.width = negative + "%";
    }

    if (document.getElementById('neuBar')) {
        document.getElementById('neuBar').style.width = neutral + "%";
    }

    const audienceMood = document.getElementById('audienceMoodText');
    const impactLevel = document.getElementById('impactLevelText');
    const trendSignal = document.getElementById('trendSignalText');

    if (audienceMood) {
        if (positive > negative && positive > neutral) {
            audienceMood.innerText = "Positive audience response";
        }
        else if (negative > positive && negative > neutral) {
            audienceMood.innerText = "Critical audience response";
        }
        else {
            audienceMood.innerText = "Neutral audience response";
        }
    }

    if (impactLevel) {
        if (total >= 100) {
            impactLevel.innerText = "High engagement";
        }
        else if (total >= 40) {
            impactLevel.innerText = "Medium engagement";
        }
        else {
            impactLevel.innerText = "Low engagement";
        }
    }

    if (trendSignal) {
        if (positive >= negative) {
            trendSignal.innerText = "Improving sentiment";
        }
        else {
            trendSignal.innerText = "Needs attention";
        }
    }
}


function renderSentimentDonut(total, positive, negative, neutral) {

    const ctx = document.getElementById('youtubeDonutChart');

    if (!ctx) {
        return;
    }

    if (youtubeChart) {
        youtubeChart.destroy();
    }

    youtubeChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: [
                'Positive',
                'Negative',
                'Neutral'
            ],
            datasets: [{
                data: [
                    positive,
                    negative,
                    neutral
                ],
                backgroundColor: [
                    '#22c55e',
                    '#ef4444',
                    '#3b82f6'
                ],
                borderWidth: 0,
                hoverOffset: 10
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '68%',
            plugins: {
                legend: {
                    position: 'right',
                    labels: {
                        usePointStyle: true,
                        boxWidth: 10,
                        color: '#334155',
                        font: {
                            size: 13,
                            weight: '600'
                        }
                    }
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return context.label + ': ' + context.raw + '%';
                        }
                    }
                }
            }
        },
        plugins: [{
            id: 'centerText',
            beforeDraw: function(chart) {
                const width = chart.width;
                const height = chart.height;
                const ctx = chart.ctx;

                ctx.restore();

                ctx.font = '700 34px Arial';
                ctx.fillStyle = '#0f172a';
                ctx.textBaseline = 'middle';
                ctx.textAlign = 'center';

                ctx.fillText(total, width / 2 - 70, height / 2 - 10);

                ctx.font = '600 13px Arial';
                ctx.fillStyle = '#64748b';
                ctx.fillText('Total Comments', width / 2 - 70, height / 2 + 22);

                ctx.save();
            }
        }]
    });
}