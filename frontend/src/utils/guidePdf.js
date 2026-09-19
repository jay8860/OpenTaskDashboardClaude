import { VISION_PARAGRAPHS, AI_TELEGRAM_HIGHLIGHT, GETTING_STARTED_STEPS, FEATURES } from './guideContent';

// Builds and triggers a download of the full step-by-step guide as a PDF.
// Kept out of any single page so both the pre-login screen (Login.jsx) and
// the in-app Guide page can offer the same download without duplicating
// this layout code.
export const buildGuidePdf = async () => {
    const { default: jsPDF } = await import('jspdf');
    const doc = new jsPDF({ unit: 'pt', format: 'a4' });
    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    const margin = 56;
    const maxWidth = pageWidth - margin * 2;
    let y = margin;

    const ensureSpace = (needed) => {
        if (y + needed > pageHeight - margin) {
            doc.addPage();
            y = margin;
        }
    };

    const addHeading = (text, size = 16) => {
        ensureSpace(size + 14);
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(size);
        doc.setTextColor(30, 27, 75);
        doc.text(text, margin, y);
        y += size + 10;
    };

    const addParagraph = (text, size = 10.5) => {
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(size);
        doc.setTextColor(51, 65, 85);
        const lines = doc.splitTextToSize(text, maxWidth);
        lines.forEach((line) => {
            ensureSpace(size + 4);
            doc.text(line, margin, y);
            y += size + 4;
        });
        y += 6;
    };

    const addSteps = (steps) => {
        steps.forEach((step, i) => {
            const prefix = `${i + 1}. `;
            doc.setFont('helvetica', 'normal');
            doc.setFontSize(10.5);
            doc.setTextColor(51, 65, 85);
            const lines = doc.splitTextToSize(prefix + step, maxWidth - 10);
            lines.forEach((line) => {
                ensureSpace(15);
                doc.text(line, margin + 10, y);
                y += 15;
            });
        });
        y += 6;
    };

    // Cover
    doc.setFillColor(67, 56, 202);
    doc.rect(0, 0, pageWidth, 140, 'F');
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(24);
    doc.setTextColor(255, 255, 255);
    doc.text('Task Monitoring Dashboard', margin, 70);
    doc.setFontSize(14);
    doc.setFont('helvetica', 'normal');
    doc.text('Getting Started Guide', margin, 96);
    y = 170;

    addHeading('Why This Platform Exists');
    VISION_PARAGRAPHS.forEach((p) => addParagraph(p));

    addHeading(AI_TELEGRAM_HIGHLIGHT.title);
    addParagraph(AI_TELEGRAM_HIGHLIGHT.body);

    addHeading('Getting Started');
    addSteps(GETTING_STARTED_STEPS);

    doc.addPage();
    y = margin;
    addHeading('What You Can Do Here', 18);

    FEATURES.forEach((feature) => {
        ensureSpace(40);
        addHeading(feature.title + (feature.adminOnly ? '  (Administrators)' : ''), 13);
        addParagraph(feature.blurb, 10);
        if (feature.steps?.length) addSteps(feature.steps);
    });

    doc.save('Task-Monitoring-Dashboard-Guide.pdf');
};
