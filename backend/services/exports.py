"""Reports generated directly from terminal engine summaries and trace frames."""
import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape


CSV_FIELDS = ('t_ms','controller','position_m','lateral_m','speed_kmh','speed_cmd_kmh',
              'distance_m','ttc_s','margin_m','actual_accel_ms2','decel_ms2','power_kw',
              'power_cap_kw','battery_temp_c','mu','rain_intensity','visibility_m','collision','mode','ttl_drops')


def csv_rows(frames):
    output=StringIO(newline='')
    writer=csv.DictWriter(output,fieldnames=CSV_FIELDS,extrasaction='ignore')
    writer.writeheader()
    yield output.getvalue()
    for frame in frames:
        output.seek(0); output.truncate()
        writer.writerow(frame)
        yield output.getvalue()


def report_pdf(run_id, result):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer=BytesIO()
    doc=SimpleDocTemplate(buffer,pagesize=A4,title=f'MAC LAB Experiment {run_id[:8]}',author='MAC LAB')
    style=getSampleStyleSheet()
    navy=colors.HexColor('#101c2d')
    ice=colors.HexColor('#e9f3fa')
    style['Title'].textColor=navy
    config=result['config']
    story=[Paragraph('MAC LAB | Experiment report',style['Title']),
           Paragraph(f'Scenario {config["scenario"]} · Seed {config["seed"]} · Run {run_id[:8]}',style['Normal']),
           Paragraph(f'{result["elapsed_ms"]/1000:.2f} of {result["duration_ms"]/1000:.2f} s · '+
                     ('Completed' if result['complete'] else 'Partial observation'),style['Normal']),
           Spacer(1,14),Paragraph('Controller outcomes',style['Heading2'])]
    columns=[('Arbitrated',result['arbitrated'])]
    if result['baseline']: columns.append(('Baseline',result['baseline']))
    metrics=[('Minimum in-path clearance','min_distance_m','m'),('Minimum TTC','min_ttc_s','s'),
             ('Minimum safety margin','min_margin_m','m'),('Time from stop request','stopping_time_s','s'),
             ('Peak battery temperature','peak_battery_temp_c','°C')]
    rows=[['Metric',*[label for label,_ in columns]],
          ['Contact',*['Collision' if record['metrics']['collision'] else 'No collision' for _,record in columns]]]
    for title,key,unit in metrics:
        rows.append([title,*[f'{value:.2f} {unit}' if (value:=record['metrics'][key]) is not None else 'Unavailable'
                             for _,record in columns]])
    rows.append(['Safety margin target', *['Unavailable' if record['metrics']['minimum_margin_breached'] is None else
                  'Breached' if record['metrics']['minimum_margin_breached'] else 'Met' for _,record in columns]])
    table=Table(rows,colWidths=[213, *(110 for _ in columns)],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[ice,colors.white]),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
    story.append(table)
    story.extend([Spacer(1,16),Paragraph('Interpretation',style['Heading2']),
        Paragraph('Clearance measures the smallest in-path bumper gap. Safety margin subtracts modeled stopping distance. '
                  'TTC is only finite during approach. Stopping time starts at the uninterrupted stop request. '
                  'Controller trajectories can expose them to different in-path obstacles.',style['Normal']),
        Paragraph(f'The safety margin target is {result["arbitrated"]["metrics"]["minimum_margin_target_m"]:.0f} m. '
                  'Contact avoidance alone does not establish that this target was met.',style['Normal']),
        Spacer(1,12),Paragraph('Recorded events',style['Heading2'])])
    if not result['events']: story.append(Paragraph('No discrete events recorded.',style['Normal']))
    for event in result['events']:
        fault=event.get('fault') or {}
        title=event.get('title') or fault.get('kind') or event['source']
        title=escape(title.replace('_',' '))
        description=escape(event.get('description') or '; '.join(f'{key}: {value}' for key,value in (event.get('outcomes') or {}).items()))
        story.append(Paragraph(f'<b>{event["t_ms"]/1000:.3f} s</b> &nbsp; {title} {description}',style['Normal']))

    def footer(canvas, document):
        canvas.setFont('Helvetica',8)
        canvas.setFillColor(navy)
        canvas.drawString(doc.leftMargin,35,'MAC LAB · Educational simulation · No automotive safety certification')
        canvas.drawRightString(A4[0]-doc.rightMargin,35,str(document.page))

    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return buffer.getvalue()
