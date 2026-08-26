document.addEventListener('DOMContentLoaded', () => {
    const runBtn = document.getElementById('run-btn');
    const resultsGrid = document.getElementById('results-grid');
    const timestampSpan = document.getElementById('timestamp');
    const cardTemplate = document.getElementById('card-template');

    // Stats
    const overallHealth = document.getElementById('overall-health');
    const activeIncidents = document.getElementById('active-incidents');
    const passedChecks = document.getElementById('passed-checks');

    runBtn.addEventListener('click', runDiagnostics);

    async function runDiagnostics() {
        // Set loading state
        runBtn.classList.add('loading');
        runBtn.innerHTML = `
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="12" y1="2" x2="12" y2="6"></line>
                <line x1="12" y1="18" x2="12" y2="22"></line>
                <line x1="4.93" y1="4.93" x2="7.76" y2="7.76"></line>
                <line x1="16.24" y1="16.24" x2="19.07" y2="19.07"></line>
                <line x1="2" y1="12" x2="6" y2="12"></line>
                <line x1="18" y1="12" x2="22" y2="12"></line>
                <line x1="4.93" y1="19.07" x2="7.76" y2="16.24"></line>
                <line x1="16.24" y1="7.76" x2="19.07" y2="4.93"></line>
            </svg>
            Running...
        `;

        resultsGrid.innerHTML = '';
        overallHealth.textContent = '--%';
        activeIncidents.textContent = '-';
        passedChecks.textContent = '-';
        
        try {
            const response = await fetch('/api/diagnostics');
            const data = await response.json();

            if (data.status === 'success') {
                renderResults(data.data);
                timestampSpan.textContent = `Last run: ${new Date().toLocaleTimeString()}`;
            } else {
                showError(data.message);
            }
        } catch (err) {
            showError('Failed to connect to the diagnostic engine.');
            console.error(err);
        } finally {
            // Reset button state
            runBtn.classList.remove('loading');
            runBtn.innerHTML = `
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polygon points="5 3 19 12 5 21 5 3"></polygon>
                </svg>
                Run Diagnostics
            `;
        }
    }

    function renderResults(results) {
        resultsGrid.innerHTML = '';
        
        let passed = 0;
        let incidents = 0;
        let totalScore = 0;

        results.forEach((item, index) => {
            const cr = item.check_result;
            const rca = item.rca_result;

            // Update stats
            if (cr.status === 'OK') {
                passed++;
                totalScore += 100;
            } else {
                incidents++;
                // Simple heuristic for score calculation
                totalScore += (cr.value !== null && !isNaN(cr.value)) ? Math.min(100, Math.max(0, 100 - cr.value)) : 50;
            }

            // Clone template
            const clone = cardTemplate.content.cloneNode(true);
            const card = clone.querySelector('.result-card');
            
            // Add staggered animation delay
            card.style.animationDelay = `${index * 0.1}s`;

            // Populate data
            clone.querySelector('.check-name').textContent = cr.check_name;
            
            const badge = clone.querySelector('.status-badge');
            badge.textContent = cr.status;
            badge.classList.add(cr.status.toLowerCase());

            // Metric
            const val = cr.value !== null ? `${cr.value} ${cr.unit}` : 'N/A';
            clone.querySelector('.metric-value').textContent = val;

            // Diagnosis
            clone.querySelector('.diagnosis-text').textContent = cr.diagnosis;

            // RCA
            clone.querySelector('.rca-text').textContent = rca.root_cause;

            // Actions
            const actionsList = clone.querySelector('.action-list');
            if (rca.action_steps && rca.action_steps.length > 0) {
                rca.action_steps.forEach(step => {
                    const li = document.createElement('li');
                    li.textContent = step;
                    actionsList.appendChild(li);
                });
            } else {
                clone.querySelector('.rca-actions').style.display = 'none';
            }

            resultsGrid.appendChild(clone);
        });

        // Update Overview Stats
        const avgScore = results.length > 0 ? Math.round(totalScore / results.length) : 0;
        overallHealth.textContent = `${avgScore}%`;
        
        // Colorize overall health
        overallHealth.className = 'stat-value ' + 
            (avgScore >= 90 ? 'text-success' : (avgScore >= 70 ? 'text-warning' : 'text-danger'));

        activeIncidents.textContent = incidents;
        passedChecks.textContent = `${passed} / ${results.length}`;
    }

    function showError(message) {
        resultsGrid.innerHTML = `
            <div class="empty-state" style="color: var(--status-crit); border-color: var(--status-crit);">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin-bottom: 1rem;">
                    <circle cx="12" cy="12" r="10"></circle>
                    <line x1="12" y1="8" x2="12" y2="12"></line>
                    <line x1="12" y1="16" x2="12.01" y2="16"></line>
                </svg>
                <h3>Engine Error</h3>
                <p>${message}</p>
            </div>
        `;
    }
});
