'use strict';

document.addEventListener('DOMContentLoaded', function() {
    Auth.redirectIfNotLoggedIn();

    // --- Elements ---
    var tabs = document.querySelectorAll('.tab-btn');
    var tabSections = document.querySelectorAll('.tab-panel');

    // Watch tab elements
    var demoSelect = document.getElementById('demoSelect');
    var playPauseBtn = document.getElementById('playPauseBtn');
    var stopBtn = document.getElementById('stopBtn');
    var speedSelect = document.getElementById('speedSelect');
    var stepIndicator = document.getElementById('stepIndicator');

    // Try It tab elements
    var penTool = document.getElementById('penTool');
    var eraserTool = document.getElementById('eraserTool');
    var colorPicker = document.getElementById('colorPicker');
    var brushSize = document.getElementById('brushSize');
    var clearCanvas = document.getElementById('clearCanvas');
    var undoBtn = document.getElementById('undoBtn');
    var referenceToggle = document.getElementById('referenceToggle');

    // Submit tab elements
    var uploadArea = document.getElementById('uploadArea');
    var fileInput = document.getElementById('fileInput');
    var submissionPreview = document.getElementById('submissionPreview');
    var previewImage = document.getElementById('previewImage');
    var openCameraBtn = document.getElementById('openCameraBtn');
    var videoPreview = document.getElementById('videoPreview');
    var cameraFeed = document.getElementById('cameraFeed');
    var captureBtn = document.getElementById('captureBtn');
    var evaluateBtn = document.getElementById('evaluateBtn');
    var evaluationResults = document.getElementById('evaluationResults');
    var scoreCircle = document.getElementById('scoreCircle');
    var scoreValue = document.getElementById('scoreValue');
    var scoreMeter = document.getElementById('scoreMeter');
    var strengthsList = document.getElementById('strengthsList');
    var improvementsList = document.getElementById('improvementsList');
    var detailedFeedback = document.getElementById('detailedFeedback');
    var evaluationLoading = document.getElementById('evaluationLoading');
    var evaluationEngine = document.getElementById('evaluationEngine');
    var evaluationLevel = document.getElementById('evaluationLevel');
    var scoreMethodNote = document.getElementById('scoreMethodNote');
    var referenceMatchScore = document.getElementById('referenceMatchScore');
    var comparisonCaptureNotes = document.getElementById('comparisonCaptureNotes');
    var evalReferenceBtn = document.getElementById('evalReferenceBtn');
    var evalReferenceInput = document.getElementById('evalReferenceInput');
    var evalReferenceName = document.getElementById('evalReferenceName');
    var evalReferenceThumb = document.getElementById('evalReferenceThumb');
    var comparisonResult = document.getElementById('comparisonResult');
    var comparisonImage = document.getElementById('comparisonImage');
    var comparisonMarks = document.getElementById('comparisonMarks');
    var metricBreakdown = document.getElementById('metricBreakdown');
    var metricBars = document.getElementById('metricBars');

    // Reference tab elements
    var referenceUploadArea = document.getElementById('referenceUploadArea');
    var referenceFileInput = document.getElementById('referenceFileInput');
    var referencePreview = document.getElementById('referencePreview');
    var referencePreviewImage = document.getElementById('referencePreviewImage');
    var analyzeReferenceBtn = document.getElementById('analyzeReferenceBtn');
    var generateTutorialBtn = document.getElementById('generateTutorialBtn');
    var referenceLoading = document.getElementById('referenceLoading');
    var analysisResults = document.getElementById('analysisResults');
    var tutorialResults = document.getElementById('tutorialResults');
    var tutorialSkillLevel = document.getElementById('tutorialSkillLevel');

    // --- State ---
    var currentDemoId = null;
    var drawingCanvas = null;
    var animationPlayer = null;
    var capturedImageBlob = null;
    var uploadedImageBlob = null;
    var referenceImageFile = null;
    var evaluationReferenceFile = null;

    // --- Tab Switching ---
    tabs.forEach(function(tab) {
        tab.addEventListener('click', function() {
            var target = this.dataset.tab;
            tabs.forEach(function(t) { t.classList.remove('active', 'tab-btn--active'); });
            this.classList.add('active');
            tabSections.forEach(function(s) {
                s.style.display = s.id === 'tab-' + target ? 'block' : 'none';
            });
        });
    });

    // Activate default tab (Watch)
    var defaultTab = document.querySelector('.tab-btn[data-tab="watch"]');
    if (defaultTab) defaultTab.click();

    // --- Watch & Learn Tab ---
    // Populate demo selector from CanvasDraw demonstrations
    if (demoSelect && CanvasDraw && CanvasDraw.DEMONSTRATIONS) {
        var demos = Object.values(CanvasDraw.DEMONSTRATIONS);
        demoSelect.innerHTML = '';
        demos.forEach(function(demo) {
            if (demo && demo.id && demo.title) {
                var opt = document.createElement('option');
                opt.value = demo.id;
                opt.textContent = demo.title;
                demoSelect.appendChild(opt);
            }
        });
        // Auto-load first demo
        if (demoSelect.options.length > 0) {
            loadDemo(demoSelect.value);
        }
    }

    demoSelect?.addEventListener('change', function() {
        var demoId = this.value;
        if (!demoId) return;
        loadDemo(demoId);
    });

    playPauseBtn?.addEventListener('click', function() {
        if (!animationPlayer) return;
        if (animationPlayer.isPlaying) {
            animationPlayer.pause();
            playPauseBtn.innerHTML = '<i class="fas fa-play"></i> Play';
        } else {
            animationPlayer.play();
            playPauseBtn.innerHTML = '<i class="fas fa-pause"></i> Pause';
        }
    });

    stopBtn?.addEventListener('click', function() {
        if (!animationPlayer) return;
        animationPlayer.stop();
        playPauseBtn.innerHTML = '<i class="fas fa-play"></i> Play';
        if (stepIndicator) {
            var stepInfo = animationPlayer.getCurrentStep();
            stepIndicator.textContent = 'Step 0 / ' + (stepInfo ? stepInfo.total : 0);
        }
    });

    speedSelect?.addEventListener('change', function() {
        var speed = parseFloat(this.value);
        if (animationPlayer) animationPlayer.setSpeed(speed);
    });

    function loadDemo(demoId) {
        currentDemoId = demoId;
        if (!CanvasDraw || !CanvasDraw.AnimationPlayer) {
            UI.showToast('Animation player not available.', 'error');
            return;
        }

        // Clean up previous player
        if (animationPlayer) {
            animationPlayer.stop();
        }

        animationPlayer = new CanvasDraw.AnimationPlayer('animationCanvas');
        var loaded = animationPlayer.load(demoId);
        if (loaded) {
            animationPlayer.onStepChange = function(stepInfo) {
                if (stepIndicator && stepInfo) {
                    stepIndicator.textContent = 'Step ' + (stepInfo.index + 1) + ' / ' + stepInfo.total;
                }
            };
            animationPlayer.onComplete = function() {
                UI.showToast('Drawing complete!', 'success');
                playPauseBtn.innerHTML = '<i class="fas fa-play"></i> Play';
            };
            if (stepIndicator) {
                var totalSteps = (CanvasDraw.DEMONSTRATIONS[demoId]?.steps || []).length;
                stepIndicator.textContent = 'Step 0 / ' + totalSteps;
            }
            animationPlayer.play();
            playPauseBtn.innerHTML = '<i class="fas fa-pause"></i> Pause';
        } else {
            UI.showToast('Could not load demonstration.', 'error');
        }
    }

    // --- Try It Yourself Tab ---
    function initDrawingCanvas() {
        if (!CanvasDraw || !CanvasDraw.DrawingCanvas) return;
        if (drawingCanvas) return;
        drawingCanvas = new CanvasDraw.DrawingCanvas('drawCanvas');
    }

    // Initialize when Try It tab is shown
    document.querySelector('.tab-btn[data-tab="draw"]')?.addEventListener('click', function() {
        setTimeout(initDrawingCanvas, 100);
    });

    penTool?.addEventListener('click', function() {
        if (!drawingCanvas) return;
        drawingCanvas.setTool('pen');
        penTool.classList.add('active');
        eraserTool.classList.remove('active');
    });

    eraserTool?.addEventListener('click', function() {
        if (!drawingCanvas) return;
        drawingCanvas.setTool('eraser');
        eraserTool.classList.add('active');
        penTool.classList.remove('active');
    });

    colorPicker?.addEventListener('input', function() {
        if (!drawingCanvas) return;
        drawingCanvas.setColor(this.value);
    });

    brushSize?.addEventListener('input', function() {
        var size = parseInt(this.value, 10);
        if (!drawingCanvas) return;
        drawingCanvas.setBrushSize(size);
    });

    clearCanvas?.addEventListener('click', function() {
        if (!drawingCanvas) return;
        drawingCanvas.clearCanvas();
    });

    undoBtn?.addEventListener('click', function() {
        if (!drawingCanvas) return;
        drawingCanvas.undo();
    });

    referenceToggle?.addEventListener('change', function() {
        if (!drawingCanvas || !currentDemoId) return;
        var demoData = CanvasDraw.DEMONSTRATIONS[currentDemoId];
        if (demoData && demoData.referenceImage) {
            drawingCanvas.setReferenceImage(this.checked ? demoData.referenceImage : null);
        }
    });

    // --- Submit & Evaluate Tab ---
    uploadArea?.addEventListener('click', function() {
        fileInput?.click();
    });

    uploadArea?.addEventListener('dragover', function(e) {
        e.preventDefault();
        this.classList.add('dragover');
    });

    uploadArea?.addEventListener('dragleave', function() {
        this.classList.remove('dragover');
    });

    uploadArea?.addEventListener('drop', function(e) {
        e.preventDefault();
        this.classList.remove('dragover');
        var file = e.dataTransfer.files[0];
        if (file) handleFileSelect(file);
    });

    fileInput?.addEventListener('change', function(e) {
        var file = e.target.files[0];
        if (file) handleFileSelect(file);
    });

    function handleFileSelect(file) {
        if (!file) return;
        uploadedImageBlob = file;
        capturedImageBlob = null;
        if (submissionPreview) submissionPreview.style.display = 'block';
        var reader = new FileReader();
        reader.onload = function(ev) {
            if (previewImage) previewImage.src = ev.target.result;
        };
        reader.readAsDataURL(file);
    }

    openCameraBtn?.addEventListener('click', function() {
        if (typeof CameraCapture === 'undefined') {
            UI.showToast('Camera module not available.', 'error');
            return;
        }
        CameraCapture.openCamera('cameraFeed', { facingMode: 'environment' })
            .then(function() {
                if (videoPreview) videoPreview.style.display = 'block';
            })
            .catch(function(err) {
                UI.showToast(err.message || 'Could not access camera.', 'error');
            });
    });

    captureBtn?.addEventListener('click', function() {
        if (typeof CameraCapture === 'undefined') return;
        try {
            var dataUrl = CameraCapture.capturePhoto('captureCanvas');
            if (dataUrl) {
                capturedImageBlob = CameraCapture.getCapturedImageFile('sketch.png');
                uploadedImageBlob = null;
                if (previewImage) previewImage.src = dataUrl;
                if (submissionPreview) submissionPreview.style.display = 'block';
                if (videoPreview) videoPreview.style.display = 'none';
                CameraCapture.closeCamera();
            }
        } catch (err) {
            UI.showToast('Failed to capture photo.', 'error');
        }
    });

    evaluateBtn?.addEventListener('click', evaluateSketch);

    // --- Reference image for the OpenCV comparison ---
    evalReferenceBtn?.addEventListener('click', function() { evalReferenceInput?.click(); });
    evalReferenceInput?.addEventListener('change', function(e) {
        handleEvaluationReference(e.target.files[0]);
    });

    function showReferenceSelection(file, isExplicit) {
        if (!file) return;
        evaluationReferenceFile = isExplicit ? file : null;
        if (evalReferenceName) {
            evalReferenceName.textContent = file.name + ' · ' +
                Math.round(file.size / 1024) + ' KB';
        }
        var reader = new FileReader();
        reader.onload = function(ev) {
            if (evalReferenceThumb) {
                evalReferenceThumb.src = ev.target.result;
                evalReferenceThumb.style.display = 'block';
            }
        };
        reader.readAsDataURL(file);
    }

    function handleEvaluationReference(file) {
        if (!file) return;
        if (!/^image\/(jpeg|png|webp|bmp)$/i.test(file.type)) {
            UI.showToast('Use a JPG, PNG, WebP or BMP image.', 'error');
            return;
        }
        if (file.size > 10 * 1024 * 1024) {
            UI.showToast('Reference image must be smaller than 10 MB.', 'error');
            return;
        }
        showReferenceSelection(file, true);
    }

    async function evaluateSketch() {
        var imageBlob = capturedImageBlob || uploadedImageBlob;
        if (!imageBlob) {
            UI.showToast('Please upload or capture an image first.', 'error');
            return;
        }

        if (evaluationLoading) evaluationLoading.style.display = 'block';
        if (evaluationResults) evaluationResults.style.display = 'none';
        evaluateBtn.disabled = true;
        evaluateBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Analysing...';

        try {
            var formData = new FormData();
            var ext = imageBlob.type === 'image/png' ? 'png' : 'jpg';
            formData.append('image', imageBlob, 'sketch.' + ext);
            formData.append('exercise', currentDemoId || 'General Sketch');
            formData.append('skill_level', tutorialSkillLevel?.value || 'intermediate');

            var referenceBlob = evaluationReferenceFile || referenceImageFile;
            if (referenceBlob) {
                formData.append('reference', referenceBlob, 'reference.png');
            }

            var result = await API.evaluateSketch(formData);

            if (evaluationLoading) evaluationLoading.style.display = 'none';
            if (evaluationResults) evaluationResults.style.display = 'block';

            var hasReference = !!result.reference_image;
            var noReliableOfflineScore = result.engine === 'Sample' && !hasReference;
            if (scoreMeter) scoreMeter.style.display = noReliableOfflineScore ? 'none' : 'block';
            if (!noReliableOfflineScore) displayScore(result.mastery_score ?? result.score ?? result.overall_score ?? 0);
            if (referenceMatchScore) {
                referenceMatchScore.textContent = result.reference_match_score === null || result.reference_match_score === undefined
                    ? ''
                    : 'Visual reference match: ' + result.reference_match_score + '/100';
            }
            if (evaluationLevel) {
                evaluationLevel.textContent = result.skill_level
                    ? '· ' + result.skill_level + ' criteria'
                    : '';
            }
            renderScoreMethod(result);
            renderList(strengthsList, result.strengths || []);
            renderList(improvementsList, result.improvements || []);
            if (evaluationEngine) {
                evaluationEngine.textContent = result.engine ? '· via ' + result.engine : '';
            }

            var feedback = result.feedback || result.evaluation_result ||
                result.detailed_feedback || 'No detailed feedback available.';
            if (detailedFeedback) {
                if (window.AtelierMarkdown) {
                    detailedFeedback.innerHTML = AtelierMarkdown.render(feedback);
                } else {
                    detailedFeedback.textContent = feedback;
                }
            }
            renderComparison(result);
            renderMetrics(result.metrics);
            renderMarks(result.marks || []);
            renderCaptureDiagnostics(result.capture_diagnostics);
        } catch (err) {
            if (evaluationLoading) evaluationLoading.style.display = 'none';
            UI.showToast(err.message || 'Evaluation failed. Please try again.', 'error');
        } finally {
            evaluateBtn.disabled = false;
            evaluateBtn.innerHTML = '<i class="fas fa-robot"></i> Compare & Evaluate';
        }
    }

    function renderComparison(result) {
        var path = result.comparison_image;
        if (!comparisonResult) return;
        if (!path) {
            comparisonResult.style.display = 'none';
            return;
        }
        if (comparisonImage) {
            var base = (typeof API !== 'undefined' && API.MEDIA_URL)
                ? API.MEDIA_URL : 'http://127.0.0.1:8000/media/';
            comparisonImage.src = /^https?:\/\//.test(path) ? path : base + path;
        }
        comparisonResult.style.display = 'block';
    }

    function renderMarks(marks) {
        if (!comparisonMarks) return;
        if (!marks || !marks.length) {
            comparisonMarks.innerHTML = '<p class="comparison-no-marks">No stable local differences large enough to mark after photo cleanup and freehand tolerance.</p>';
            return;
        }
        comparisonMarks.innerHTML = '<strong>Stable areas to review</strong><ul>' + marks.map(function(mark) {
            var category = UI.escapeHtml(mark.category || 'contour');
            var kind = mark.kind === 'missing'
                ? 'reference ' + category + ' missing in your sketch'
                : 'extra student ' + category;
            return '<li><span class="mark-number">' + Number(mark.number) + '</span> <strong>' +
                UI.escapeHtml(mark.position || 'drawing') + ':</strong> ' + kind + '</li>';
        }).join('') + '</ul>';
    }

    function renderScoreMethod(result) {
        if (!scoreMethodNote) return;
        var level = result.skill_level || tutorialSkillLevel?.value || 'intermediate';
        var weights = result.scoring_weights || {};
        var parts = Object.keys(weights).map(function(label) {
            return label + ' ' + Math.round(Number(weights[label]) || 0) + '%';
        });
        var referenceWeights = result.reference_weights || {};
        var referenceParts = Object.keys(referenceWeights).map(function(label) {
            return label + ' ' + Math.round(Number(referenceWeights[label]) || 0) + '%';
        });
        var targets = result.mastery_targets || {};
        var tolerance = result.analysis_details && result.analysis_details.human_variation
            ? result.analysis_details.human_variation.freehand_tolerance_pixels
            : 10;
        var note = parts.length
            ? level.charAt(0).toUpperCase() + level.slice(1) +
                ' mastery score compares the fixed visual metrics with level-specific standards. '
            : level.charAt(0).toUpperCase() + level.slice(1) +
                ' standalone assessment; no reference-based mastery score is available.';
        if (parts.length) note += ' Mastery weights: ' + parts.join(' · ') + '.';
        if (referenceParts.length) {
            note += ' Reference-match weights (same at every level): ' + referenceParts.join(' · ') + '.';
        }
        if (Object.keys(targets).length) {
            var targetList = Object.keys(targets).map(function(label) {
                return label + ' ≥' + Math.round(Number(targets[label]) || 0);
            });
            note += ' The reference-match metrics stay fixed; level standards: ' + targetList.join(', ') + '.';
        }
        if (tolerance) note += ' The hand-drawing tolerance is fixed at about ' + tolerance + ' px for every level.';
        scoreMethodNote.textContent = note;
    }

    function renderCaptureDiagnostics(diagnostics) {
        if (!comparisonCaptureNotes) return;
        if (!diagnostics) {
            comparisonCaptureNotes.innerHTML = '';
            return;
        }
        var warnings = diagnostics.warnings || [];
        var notes = diagnostics.notes || [];
        var html = '';
        if (warnings.length) {
            html += '<div class="capture-warning"><strong>Photo reliability</strong><ul>' +
                warnings.map(function(item) { return '<li>' + UI.escapeHtml(item) + '</li>'; }).join('') +
                '</ul></div>';
        }
        if (notes.length) {
            html += '<div><strong>Photo cleanup</strong><ul>' +
                notes.map(function(item) { return '<li>' + UI.escapeHtml(item) + '</li>'; }).join('') +
                '</ul></div>';
        }
        comparisonCaptureNotes.innerHTML = html;
    }

    function renderMetrics(metrics) {
        if (!metricBreakdown || !metricBars) return;
        if (!metrics || !Object.keys(metrics).length) {
            metricBreakdown.style.display = 'none';
            return;
        }
        metricBars.innerHTML = Object.keys(metrics).map(function(label) {
            var value = Math.min(100, Math.max(0, Number(metrics[label]) || 0));
            var tone = value >= 75 ? 'good' : value >= 50 ? 'mid' : 'low';
            return '<div class="metric-row">' +
                '<span class="metric-label">' + UI.escapeHtml(label) + '</span>' +
                '<div class="metric-track"><div class="metric-fill ' + tone +
                '" style="width:' + value + '%"></div></div>' +
                '<span class="metric-value">' + Math.round(value) + '</span>' +
                '</div>';
        }).join('');
        metricBreakdown.style.display = 'block';
    }

    function displayScore(score) {
        if (!scoreCircle || !scoreValue) return;
        var normalizedScore = Math.min(100, Math.max(0, score));
        var circumference = 2 * Math.PI * 54;
        var offset = circumference - (normalizedScore / 100) * circumference;

        scoreValue.textContent = normalizedScore;

        scoreCircle.style.strokeDasharray = circumference;
        scoreCircle.style.strokeDashoffset = offset;
    }

    function renderList(container, items) {
        if (!container) return;
        if (!items || items.length === 0) {
            container.innerHTML = '<li class="list-item">None</li>';
            return;
        }
        container.innerHTML = items.map(function(item) {
            var content = window.AtelierMarkdown
                ? AtelierMarkdown.render(item)
                : UI.escapeHtml(item);
            return '<li class="list-item">' + content + '</li>';
        }).join('');
    }

    // --- Reference Image Handling ---
    referenceUploadArea?.addEventListener('click', function() {
        referenceFileInput?.click();
    });
    referenceUploadArea?.addEventListener('dragover', function(e) {
        e.preventDefault();
        this.classList.add('dragover');
    });
    referenceUploadArea?.addEventListener('dragleave', function() {
        this.classList.remove('dragover');
    });
    referenceUploadArea?.addEventListener('drop', function(e) {
        e.preventDefault();
        this.classList.remove('dragover');
        handleReferenceFile(e.dataTransfer.files[0]);
    });
    referenceFileInput?.addEventListener('change', function(e) {
        handleReferenceFile(e.target.files[0]);
    });

    function handleReferenceFile(file) {
        if (!file) return;
        if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) {
            UI.showToast('Use a JPG, PNG, or WebP image.', 'error');
            return;
        }
        if (file.size > 10 * 1024 * 1024) {
            UI.showToast('Image must be smaller than 10 MB.', 'error');
            return;
        }
        referenceImageFile = file;
        showReferenceSelection(file, false);
        var reader = new FileReader();
        reader.onload = function(ev) {
            if (referencePreviewImage) referencePreviewImage.src = ev.target.result;
            if (referencePreview) referencePreview.style.display = 'block';
        };
        reader.readAsDataURL(file);
        if (analysisResults) { analysisResults.style.display = 'none'; analysisResults.innerHTML = ''; }
        if (tutorialResults) { tutorialResults.style.display = 'none'; tutorialResults.innerHTML = ''; }
    }

    function referenceFormData() {
        if (!referenceImageFile) {
            UI.showToast('Upload a reference image first.', 'error');
            return null;
        }
        var formData = new FormData();
        formData.append('image', referenceImageFile);
        formData.append('skill_level', tutorialSkillLevel?.value || 'beginner');
        return formData;
    }

    analyzeReferenceBtn?.addEventListener('click', async function() {
        var formData = referenceFormData();
        if (!formData) return;
        analyzeReferenceBtn.disabled = true;
        if (referenceLoading) referenceLoading.style.display = 'block';
        try {
            var result = await API.analyzeReference(formData);
            if (analysisResults) {
                analysisResults.innerHTML = '<h4>Image Analysis</h4>' +
                    '<p><strong>Subject:</strong> ' + UI.escapeHtml(result.subject || 'Unknown') + '</p>' +
                    '<p><strong>Complexity:</strong> ' + UI.escapeHtml(result.complexity || 'medium') + '</p>' +
                    '<p><strong>Construction:</strong> ' + UI.escapeHtml(result.construction_structure || '') + '</p>' +
                    '<p><strong>Components:</strong> ' + UI.escapeHtml((result.components || []).join(', ')) + '</p>' +
                    '<p><strong>Basic shapes:</strong> ' + UI.escapeHtml((result.basic_shapes || []).join(', ')) + '</p>';
                analysisResults.style.display = 'block';
            }
        } catch (err) {
            UI.showToast(err.message || 'Could not analyze the reference.', 'error');
        } finally {
            analyzeReferenceBtn.disabled = false;
            if (referenceLoading) referenceLoading.style.display = 'none';
        }
    });

    generateTutorialBtn?.addEventListener('click', async function() {
        var formData = referenceFormData();
        if (!formData) return;
        generateTutorialBtn.disabled = true;
        if (referenceLoading) referenceLoading.style.display = 'block';
        try {
            var tutorial = await API.generateDrawingTutorial(formData);
            if (tutorialResults) {
                var steps = (tutorial.steps || []).map(function(step) {
                    return '<li><strong>' + UI.escapeHtml(step.title || ('Step ' + step.step)) + '</strong><br>' +
                        UI.escapeHtml(step.instruction || '') +
                        (step.shapes && step.shapes.length ? '<br><small>Shapes: ' + UI.escapeHtml(step.shapes.join(', ')) + '</small>' : '') + '</li>';
                }).join('');
                tutorialResults.innerHTML = '<h4>' + UI.escapeHtml(tutorial.title || 'Personalized Tutorial') + '</h4>' +
                    '<p><strong>Level:</strong> ' + UI.escapeHtml(tutorial.skill_level || 'beginner') +
                    ' · <strong>Estimated time:</strong> ' + UI.escapeHtml(tutorial.estimated_duration || '') + '</p>' +
                    '<ol class="tutorial-step-list">' + steps + '</ol>';
                tutorialResults.style.display = 'block';

                if (typeof SVGAnimator !== 'undefined') {
                    var animationContainer = document.getElementById('svgTutorialAnimation');
                    if (animationContainer) animationContainer.style.display = 'block';
                    var svgAnimator = new SVGAnimator.ProgressiveAnimator('tutorialSvg');
                    svgAnimator.load(tutorial.steps || []);
                    svgAnimator.onProgress = null;

                    document.getElementById('tutorialPlayBtn')?.addEventListener('click', function() {
                        svgAnimator.play();
                    }, { once: true });
                    document.getElementById('tutorialPauseBtn')?.addEventListener('click', function() {
                        svgAnimator.pause();
                    }, { once: true });
                    document.getElementById('tutorialStopBtn')?.addEventListener('click', function() {
                        svgAnimator.stop();
                        var progress = document.getElementById('tutorialStepProgress');
                        if (progress) progress.textContent = 'Step 0 / ' + (tutorial.steps || []).length;
                    }, { once: true });
                    document.getElementById('tutorialSpeed')?.addEventListener('change', function() {
                        svgAnimator.setSpeed(parseFloat(this.value));
                    }, { once: true });

                    var originalAnimateNext = svgAnimator._animateNext;
                    svgAnimator._animateNext = function() {
                        var progress = document.getElementById('tutorialStepProgress');
                        if (progress) {
                            var state = svgAnimator.getProgress();
                            progress.textContent = 'Step ' + state.current + ' / ' + state.total;
                        }
                        originalAnimateNext.call(svgAnimator);
                    };
                    var progress = document.getElementById('tutorialStepProgress');
                    if (progress) progress.textContent = 'Step 0 / ' + (tutorial.steps || []).length;
                }
            }
        } catch (err) {
            UI.showToast(err.message || 'Could not generate the tutorial.', 'error');
        } finally {
            generateTutorialBtn.disabled = false;
            if (referenceLoading) referenceLoading.style.display = 'none';
        }
    });

    // --- URL Params: ?exercise=X ---
    var urlParams = new URLSearchParams(window.location.search);
    var exerciseParam = urlParams.get('exercise');
    if (exerciseParam && demoSelect) {
        for (var i = 0; i < demoSelect.options.length; i++) {
            if (demoSelect.options[i].text.toLowerCase().indexOf(exerciseParam.toLowerCase()) !== -1 ||
                demoSelect.options[i].value.toLowerCase() === exerciseParam.toLowerCase()) {
                demoSelect.value = demoSelect.options[i].value;
                demoSelect.dispatchEvent(new Event('change'));
                var watchTab = document.querySelector('.tab-btn[data-tab="watch"]');
                if (watchTab) watchTab.click();
                break;
            }
        }
    }
});
