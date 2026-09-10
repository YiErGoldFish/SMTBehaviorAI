# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'Form_20251124.ui'
##
## Created by: Qt User Interface Compiler version 6.10.2
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QSizePolicy, QSpacerItem, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

class Ui_Form(object):
    def setupUi(self, Form):
        if not Form.objectName():
            Form.setObjectName(u"Form")
        Form.resize(1148, 904)
        Form.setMinimumSize(QSize(0, 0))
        icon = QIcon()
        icon.addFile(u"images/Ai.ico", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        Form.setWindowIcon(icon)
        Form.setStyleSheet(u"background-color: white;")
        self.horizontalLayout_7 = QHBoxLayout(Form)
        self.horizontalLayout_7.setSpacing(0)
        self.horizontalLayout_7.setObjectName(u"horizontalLayout_7")
        self.horizontalLayout_7.setContentsMargins(11, 3, 11, 3)
        self.verticalLayout_2 = QVBoxLayout()
        self.verticalLayout_2.setSpacing(5)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.horizontalLayout_6 = QHBoxLayout()
        self.horizontalLayout_6.setSpacing(12)
        self.horizontalLayout_6.setObjectName(u"horizontalLayout_6")
        self.verticalLayout = QVBoxLayout()
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.label = QLabel(Form)
        self.label.setObjectName(u"label")
        self.label.setMinimumSize(QSize(200, 200))
        self.label.setMaximumSize(QSize(16777215, 200))
        font = QFont()
        font.setPointSize(20)
        font.setBold(True)
        self.label.setFont(font)
        self.label.setStyleSheet(u"color: rgb(0, 255, 0);\n"
"image:url(images/logo.jpg);")
        self.label.setAlignment(Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignTop)

        self.verticalLayout.addWidget(self.label)

        self.label_2 = QLabel(Form)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setMinimumSize(QSize(200, 30))
        self.label_2.setMaximumSize(QSize(16777215, 30))
        font1 = QFont()
        font1.setPointSize(20)
        self.label_2.setFont(font1)
        self.label_2.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout.addWidget(self.label_2)

        self.comboBox = QComboBox(Form)
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.setObjectName(u"comboBox")
        self.comboBox.setMinimumSize(QSize(0, 21))
        self.comboBox.setStyleSheet(u"/* Material Design \u98ce\u683c */\n"
"QComboBox {\n"
"    border: 2px solid #f1f0ed;\n"
"    padding: 8px 0;\n"
"	font: 12pt \"\u5fae\u8f6f\u96c5\u9ed1\";\n"
"    color: #333;\n"
"	border-radius: 10px;\n"
"}\n"
"\n"
"QComboBox:hover {\n"
"    border-bottom: 2px solid #2196F3;\n"
"}\n"
"\n"
"QComboBox:focus {\n"
"    border-bottom: 2px solid #2196F3;\n"
"}\n"
"\n"
"QComboBox::drop-down {\n"
"    border: none;\n"
"    background: transparent;\n"
"}\n"
"\n"
"QComboBox QAbstractItemView {\n"
"    border: 1px solid #e0e0e0;\n"
"    border-radius: 4px;\n"
"    background: white;\n"
"    selection-background-color: #e3f2fd;\n"
"    selection-color: #1976D2;\n"
"    outline: none;\n"
"}")
        self.comboBox.setEditable(True)
        self.comboBox.setMaxVisibleItems(14)
        self.comboBox.setMinimumContentsLength(15)
        self.comboBox.setMinimumSize(QSize(200, 20))  # 增加高度解决文字遮挡
        self.comboBox.setIconSize(QSize(16, 16))
        self.comboBox.setLabelDrawingMode(QComboBox.LabelDrawingMode.UseStyle)
        
        # 优化ComboBox样式，调整高度
        self.comboBox.setStyleSheet(u"""
            QComboBox {
                border: 2px solid #f1f0ed;
                padding: 5px 15px;  /* 减少上下内边距 */
                font: 12pt "微软雅黑";
                color: #333;
                border-radius: 10px;
                min-width: 200px;
                min-height: 25px;  /* 减小最小高度 */
                line-height: 16px;  /* 调整行高 */
            }
            QComboBox:hover {
                border: 2px solid #2196F3;
            }
            QComboBox:focus {
                border: 2px solid #2196F3;
            }
            QComboBox::drop-down {
                border: none;
                background: transparent;
                width: 30px;
                subcontrol-origin: padding;
                subcontrol-position: top right;
            }
            QComboBox::down-arrow {
                image: url(:/path/to/arrow.png);  /* 如果有箭头图标 */
                width: 12px;
                height: 12px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #e0e0e0;
                border-radius: 4px;
                background: white;
                selection-background-color: #e3f2fd;
                selection-color: #1976D2;
                outline: none;
                min-width: 250px;
            }
            QComboBox QAbstractItemView::item {
                padding: 6px 15px;  /* 调整下拉项内边距 */
                min-height: 20px;
            }
        """)

        self.verticalLayout.addWidget(self.comboBox)

        self.label_3 = QLabel(Form)
        self.label_3.setObjectName(u"label_3")
        self.label_3.setMinimumSize(QSize(200, 30))
        self.label_3.setMaximumSize(QSize(16777215, 30))
        self.label_3.setFont(font1)
        self.label_3.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout.addWidget(self.label_3)

        self.horizontalLayout_5 = QHBoxLayout()
        self.horizontalLayout_5.setSpacing(2)
        self.horizontalLayout_5.setObjectName(u"horizontalLayout_5")
        self.tableWidget = QTableWidget(Form)
        if (self.tableWidget.columnCount() < 2):
            self.tableWidget.setColumnCount(2)
        __qtablewidgetitem = QTableWidgetItem()
        self.tableWidget.setHorizontalHeaderItem(0, __qtablewidgetitem)
        __qtablewidgetitem_step = QTableWidgetItem()
        self.tableWidget.setHorizontalHeaderItem(1, __qtablewidgetitem_step)
        if (self.tableWidget.rowCount() < 16):
            self.tableWidget.setRowCount(16)
        font2 = QFont()
        font2.setKerning(True)
        __qtablewidgetitem1 = QTableWidgetItem()
        __qtablewidgetitem1.setFont(font2);
        self.tableWidget.setVerticalHeaderItem(0, __qtablewidgetitem1)
        __qtablewidgetitem2 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(1, __qtablewidgetitem2)
        __qtablewidgetitem3 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(2, __qtablewidgetitem3)
        __qtablewidgetitem4 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(3, __qtablewidgetitem4)
        __qtablewidgetitem5 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(4, __qtablewidgetitem5)
        __qtablewidgetitem6 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(5, __qtablewidgetitem6)
        __qtablewidgetitem7 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(6, __qtablewidgetitem7)
        __qtablewidgetitem8 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(7, __qtablewidgetitem8)
        __qtablewidgetitem9 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(8, __qtablewidgetitem9)
        __qtablewidgetitem10 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(9, __qtablewidgetitem10)
        __qtablewidgetitem11 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(10, __qtablewidgetitem11)
        __qtablewidgetitem12 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(11, __qtablewidgetitem12)
        __qtablewidgetitem13 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(12, __qtablewidgetitem13)
        __qtablewidgetitem14 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(13, __qtablewidgetitem14)
        __qtablewidgetitem15 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(14, __qtablewidgetitem15)
        __qtablewidgetitem16 = QTableWidgetItem()
        self.tableWidget.setVerticalHeaderItem(15, __qtablewidgetitem16)
        brush = QBrush(QColor(172, 172, 172, 255))
        brush.setStyle(Qt.BrushStyle.NoBrush)
        brush1 = QBrush(QColor(0, 0, 0, 255))
        brush1.setStyle(Qt.BrushStyle.NoBrush)
        font3 = QFont()
        font3.setPointSize(15)
        font3.setBold(True)
        __qtablewidgetitem17 = QTableWidgetItem()
        __qtablewidgetitem17.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem17.setFont(font3);
        __qtablewidgetitem17.setBackground(brush1);
        __qtablewidgetitem17.setForeground(brush);
        self.tableWidget.setItem(0, 0, __qtablewidgetitem17)
        brush2 = QBrush(QColor(172, 172, 172, 255))
        brush2.setStyle(Qt.BrushStyle.NoBrush)
        brush3 = QBrush(QColor(0, 0, 0, 255))
        brush3.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem18 = QTableWidgetItem()
        __qtablewidgetitem18.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem18.setFont(font3);
        __qtablewidgetitem18.setBackground(brush3);
        __qtablewidgetitem18.setForeground(brush2);
        self.tableWidget.setItem(1, 0, __qtablewidgetitem18)
        brush4 = QBrush(QColor(172, 172, 172, 255))
        brush4.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem19 = QTableWidgetItem()
        __qtablewidgetitem19.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem19.setFont(font3);
        __qtablewidgetitem19.setForeground(brush4);
        self.tableWidget.setItem(2, 0, __qtablewidgetitem19)
        brush5 = QBrush(QColor(172, 172, 172, 255))
        brush5.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem20 = QTableWidgetItem()
        __qtablewidgetitem20.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem20.setFont(font3);
        __qtablewidgetitem20.setForeground(brush5);
        self.tableWidget.setItem(3, 0, __qtablewidgetitem20)
        brush6 = QBrush(QColor(172, 172, 172, 255))
        brush6.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem21 = QTableWidgetItem()
        __qtablewidgetitem21.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem21.setFont(font3);
        __qtablewidgetitem21.setForeground(brush6);
        self.tableWidget.setItem(4, 0, __qtablewidgetitem21)
        brush7 = QBrush(QColor(172, 172, 172, 255))
        brush7.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem22 = QTableWidgetItem()
        __qtablewidgetitem22.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem22.setFont(font3);
        __qtablewidgetitem22.setForeground(brush7);
        self.tableWidget.setItem(5, 0, __qtablewidgetitem22)
        brush8 = QBrush(QColor(172, 172, 172, 255))
        brush8.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem23 = QTableWidgetItem()
        __qtablewidgetitem23.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem23.setFont(font3);
        __qtablewidgetitem23.setForeground(brush8);
        self.tableWidget.setItem(6, 0, __qtablewidgetitem23)
        brush9 = QBrush(QColor(172, 172, 172, 255))
        brush9.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem24 = QTableWidgetItem()
        __qtablewidgetitem24.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem24.setFont(font3);
        __qtablewidgetitem24.setForeground(brush9);
        self.tableWidget.setItem(7, 0, __qtablewidgetitem24)
        brush10 = QBrush(QColor(172, 172, 172, 255))
        brush10.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem25 = QTableWidgetItem()
        __qtablewidgetitem25.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem25.setFont(font3);
        __qtablewidgetitem25.setForeground(brush10);
        self.tableWidget.setItem(8, 0, __qtablewidgetitem25)
        brush11 = QBrush(QColor(172, 172, 172, 255))
        brush11.setStyle(Qt.BrushStyle.NoBrush)
        brush12 = QBrush(QColor(0, 0, 0, 255))
        brush12.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem26 = QTableWidgetItem()
        __qtablewidgetitem26.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem26.setFont(font3);
        __qtablewidgetitem26.setBackground(brush12);
        __qtablewidgetitem26.setForeground(brush11);
        self.tableWidget.setItem(9, 0, __qtablewidgetitem26)
        brush13 = QBrush(QColor(172, 172, 172, 255))
        brush13.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem27 = QTableWidgetItem()
        __qtablewidgetitem27.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem27.setFont(font3);
        __qtablewidgetitem27.setBackground(brush13);
        self.tableWidget.setItem(10, 0, __qtablewidgetitem27)
        brush14 = QBrush(QColor(172, 172, 172, 255))
        brush14.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem28 = QTableWidgetItem()
        __qtablewidgetitem28.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem28.setFont(font3);
        __qtablewidgetitem28.setBackground(brush14);
        self.tableWidget.setItem(11, 0, __qtablewidgetitem28)
        brush15 = QBrush(QColor(172, 172, 172, 255))
        brush15.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem29 = QTableWidgetItem()
        __qtablewidgetitem29.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem29.setFont(font3);
        __qtablewidgetitem29.setBackground(brush15);
        self.tableWidget.setItem(12, 0, __qtablewidgetitem29)
        brush16 = QBrush(QColor(172, 172, 172, 255))
        brush16.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem30 = QTableWidgetItem()
        __qtablewidgetitem30.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem30.setFont(font3);
        __qtablewidgetitem30.setBackground(brush16);
        self.tableWidget.setItem(13, 0, __qtablewidgetitem30)
        brush17 = QBrush(QColor(172, 172, 172, 255))
        brush17.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem31 = QTableWidgetItem()
        __qtablewidgetitem31.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem31.setFont(font3);
        __qtablewidgetitem31.setBackground(brush17);
        self.tableWidget.setItem(14, 0, __qtablewidgetitem31)
        brush18 = QBrush(QColor(172, 172, 172, 255))
        brush18.setStyle(Qt.BrushStyle.NoBrush)
        __qtablewidgetitem32 = QTableWidgetItem()
        __qtablewidgetitem32.setTextAlignment(Qt.AlignCenter);
        __qtablewidgetitem32.setFont(font3);
        __qtablewidgetitem32.setBackground(brush18);
        self.tableWidget.setItem(15, 0, __qtablewidgetitem32)
        self.tableWidget.setObjectName(u"tableWidget")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.tableWidget.sizePolicy().hasHeightForWidth())
        self.tableWidget.setSizePolicy(sizePolicy)
        self.tableWidget.setMinimumSize(QSize(200, 150))
        self.tableWidget.setStyleSheet(u"")
        self.tableWidget.setLineWidth(1)
        self.tableWidget.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tableWidget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tableWidget.horizontalHeader().setDefaultSectionSize(200)
        self.tableWidget.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tableWidget.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tableWidget.setColumnWidth(1, 80)  # 设置TT列固定宽度为80像素
        self.tableWidget.verticalHeader().setVisible(True)
        self.tableWidget.verticalHeader().setCascadingSectionResizes(False)
        self.tableWidget.verticalHeader().setMinimumSectionSize(23)
        self.tableWidget.verticalHeader().setDefaultSectionSize(23)
        self.tableWidget.verticalHeader().setProperty(u"showSortIndicator", False)
        self.tableWidget.verticalHeader().setStretchLastSection(True)

        self.horizontalLayout_5.addWidget(self.tableWidget)

        self.verticalLayout.addLayout(self.horizontalLayout_5)

        self.label_6 = QLabel(Form)
        self.label_6.setObjectName(u"label_6")
        font4 = QFont()
        font4.setPointSize(12)
        font4.setBold(True)
        self.label_6.setFont(font4)
        self.label_6.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout.addWidget(self.label_6)

        self.pushButton_12 = QPushButton(Form)
        self.pushButton_12.setObjectName(u"pushButton_12")
        self.pushButton_12.setEnabled(True)
        self.pushButton_12.setMinimumSize(QSize(0, 100))
        self.pushButton_12.setMaximumSize(QSize(16777215, 250))
        font5 = QFont()
        font5.setPointSize(40)
        self.pushButton_12.setFont(font5)
        self.pushButton_12.setStyleSheet(u"border: 2px solid #f1f0ed; /* \u8bbe\u7f6e\u8fb9\u6846\u7684\u5927\u5c0f\uff0c\u6837\u5f0f\uff0c\u989c\u8272 */\n"
"border-radius: 10px;")

        self.verticalLayout.addWidget(self.pushButton_12)

        self.label_4 = QLabel(Form)
        self.label_4.setObjectName(u"label_4")
        self.label_4.setMinimumSize(QSize(200, 30))
        self.label_4.setMaximumSize(QSize(16777215, 30))
        self.label_4.setFont(font1)
        self.label_4.setStyleSheet(u"")
        self.label_4.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_4.setMargin(0)

        self.verticalLayout.addWidget(self.label_4)

        self.listWidget = QListWidget(Form)
        self.listWidget.setObjectName(u"listWidget")
        self.listWidget.setMinimumSize(QSize(200, 0))
        self.listWidget.setMaximumSize(QSize(16777215, 200))
        self.listWidget.setStyleSheet(u"QListView {\n"
"    outline: none;\n"
"    border: 2px solid #f1f0ed; /* \u8bbe\u7f6e\u8fb9\u6846\u7684\u5927\u5c0f\uff0c\u6837\u5f0f\uff0c\u989c\u8272 */\n"
"    border-radius: 10px;\n"
"}\n"
"\n"
"#listWidget::item:hover {\n"
"    background-color: #f5f5f5;\n"
"}\n"
"#listWidget::item:selected {\n"
"    border-left: 5px solid #428675;\n"
"}\n"
"\n"
"/*\n"
"#listWidget::item {\n"
"    background-color: #f1f0ed;\n"
"    color: #000000;\n"
"    border: transparent;\n"
"    padding: 8px;\n"
"}\n"
"/*\n"
"")

        self.verticalLayout.addWidget(self.listWidget)


        self.horizontalLayout_6.addLayout(self.verticalLayout)

        self.verticalLayout_3 = QVBoxLayout()
        self.verticalLayout_3.setSpacing(5)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.verticalLayout_3.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout_3 = QHBoxLayout()
        self.horizontalLayout_3.setSpacing(5)
        self.horizontalLayout_3.setObjectName(u"horizontalLayout_3")
        self.horizontalLayout_3.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setSpacing(20)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.pushButton_5 = QPushButton(Form)
        self.pushButton_5.setObjectName(u"pushButton_5")
        self.pushButton_5.setEnabled(True)
        self.pushButton_5.setMinimumSize(QSize(0, 0))
        self.pushButton_5.setMaximumSize(QSize(100, 40))
        font6 = QFont()
        font6.setPointSize(10)
        self.pushButton_5.setFont(font6)
        self.pushButton_5.setStyleSheet(u"color: rgb(0, 0, 0);\n"
"background-color: rgb(85, 255, 0);\n"
"border-radius:10px")

        self.horizontalLayout.addWidget(self.pushButton_5)

        self.pushButton_6 = QPushButton(Form)
        self.pushButton_6.setObjectName(u"pushButton_6")
        self.pushButton_6.setEnabled(True)
        self.pushButton_6.setMinimumSize(QSize(0, 0))
        self.pushButton_6.setMaximumSize(QSize(100, 40))
        self.pushButton_6.setFont(font6)
        self.pushButton_6.setStyleSheet(u"color: rgb(0, 0, 0);\n"
"background-color: rgb(85, 255, 0);\n"
"border-radius:10px")

        self.horizontalLayout.addWidget(self.pushButton_6)

        self.horizontalSpacer_3 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout.addItem(self.horizontalSpacer_3)

        self.pushButton_7 = QPushButton(Form)
        self.pushButton_7.setObjectName(u"pushButton_7")
        self.pushButton_7.setEnabled(True)
        self.pushButton_7.setMinimumSize(QSize(0, 0))
        self.pushButton_7.setMaximumSize(QSize(100, 40))
        self.pushButton_7.setFont(font6)
        self.pushButton_7.setStyleSheet(u"color: rgb(0, 0, 0);\n"
"background-color: rgb(85, 255, 0);\n"
"border-radius:10px")

        self.horizontalLayout.addWidget(self.pushButton_7)

        self.lineEdit_2 = QLineEdit(Form)
        self.lineEdit_2.setObjectName(u"lineEdit_2")
        self.lineEdit_2.setMaximumSize(QSize(500, 40))
        font7 = QFont()
        font7.setPointSize(15)
        font7.setBold(False)
        self.lineEdit_2.setFont(font7)
        self.lineEdit_2.setStyleSheet(u"border: 2px solid #f1f0ed; /* \u8bbe\u7f6e\u8fb9\u6846\u7684\u5927\u5c0f\uff0c\u6837\u5f0f\uff0c\u989c\u8272 */\n"
"color: rgb(255, 0, 0);\n"
"border-radius: 10px;")

        self.horizontalLayout.addWidget(self.lineEdit_2)

        self.horizontalSpacer_4 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout.addItem(self.horizontalSpacer_4)


        self.horizontalLayout_3.addLayout(self.horizontalLayout)


        self.verticalLayout_3.addLayout(self.horizontalLayout_3)

        self.label_9 = QLabel(Form)
        self.label_9.setObjectName(u"label_9")
        self.label_9.setEnabled(True)
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.label_9.sizePolicy().hasHeightForWidth())
        self.label_9.setSizePolicy(sizePolicy1)
        self.label_9.setMinimumSize(QSize(0, 800))
        self.label_9.setStyleSheet(u"background-color: rgb(85, 255, 255);")

        self.verticalLayout_3.addWidget(self.label_9)

        self.horizontalLayout_4 = QHBoxLayout()
        self.horizontalLayout_4.setSpacing(10)
        self.horizontalLayout_4.setObjectName(u"horizontalLayout_4")
        self.horizontalLayout_4.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setSpacing(30)
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.pushButton_8 = QPushButton(Form)
        self.pushButton_8.setObjectName(u"pushButton_8")
        self.pushButton_8.setEnabled(True)
        self.pushButton_8.setMinimumSize(QSize(0, 0))
        self.pushButton_8.setMaximumSize(QSize(100, 40))
        font8 = QFont()
        font8.setPointSize(15)
        font8.setKerning(True)
        self.pushButton_8.setFont(font8)
        self.pushButton_8.setStyleSheet(u"color: rgb(255, 255, 255);\n"
"background-color: rgb(0, 0, 255);\n"
"border-radius:10px;\n"
"")
        self.pushButton_8.setAutoDefault(False)

        self.horizontalLayout_2.addWidget(self.pushButton_8)

        self.pushButton_9 = QPushButton(Form)
        self.pushButton_9.setObjectName(u"pushButton_9")
        self.pushButton_9.setEnabled(True)
        self.pushButton_9.setMinimumSize(QSize(0, 0))
        self.pushButton_9.setMaximumSize(QSize(100, 40))
        font9 = QFont()
        font9.setPointSize(15)
        self.pushButton_9.setFont(font9)
        self.pushButton_9.setStyleSheet(u"color: rgb(255, 255, 255);\n"
"background-color: rgb(0, 0, 255);\n"
"border-radius:10px")

        self.horizontalLayout_2.addWidget(self.pushButton_9)

        self.pushButton_10 = QPushButton(Form)
        self.pushButton_10.setObjectName(u"pushButton_10")
        self.pushButton_10.setEnabled(True)
        self.pushButton_10.setMinimumSize(QSize(0, 0))
        self.pushButton_10.setMaximumSize(QSize(100, 40))
        self.pushButton_10.setFont(font9)
        self.pushButton_10.setStyleSheet(u"color: rgb(255, 255, 255);\n"
"background-color: rgb(0, 0, 255);\n"
"border-radius:10px")

        self.horizontalLayout_2.addWidget(self.pushButton_10)

        self.pushButton_11 = QPushButton(Form)
        self.pushButton_11.setObjectName(u"pushButton_11")
        self.pushButton_11.setEnabled(True)
        self.pushButton_11.setMinimumSize(QSize(0, 0))
        self.pushButton_11.setMaximumSize(QSize(100, 40))
        self.pushButton_11.setFont(font9)
        self.pushButton_11.setStyleSheet(u"color: rgb(255, 255, 255);\n"
"background-color: rgb(0, 0, 255);\n"
"border-radius:10px")

        self.horizontalLayout_2.addWidget(self.pushButton_11)


        self.horizontalLayout_4.addLayout(self.horizontalLayout_2)

        self.horizontalSpacer_2 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_4.addItem(self.horizontalSpacer_2)


        self.verticalLayout_3.addLayout(self.horizontalLayout_4)


        self.horizontalLayout_6.addLayout(self.verticalLayout_3)

        self.horizontalLayout_6.setStretch(0, 2)
        self.horizontalLayout_6.setStretch(1, 11)

        self.verticalLayout_2.addLayout(self.horizontalLayout_6)

        self.label_5 = QLabel(Form)
        self.label_5.setObjectName(u"label_5")
        self.label_5.setMinimumSize(QSize(10, 0))
        self.label_5.setMaximumSize(QSize(16777215, 10))
        font10 = QFont()
        font10.setPointSize(8)
        self.label_5.setFont(font10)
        self.label_5.setStyleSheet(u"color: rgb(134, 134, 134);")
        self.label_5.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label_5)


        self.horizontalLayout_7.addLayout(self.verticalLayout_2)


        self.retranslateUi(Form)
        self.pushButton_8.clicked.connect(Form.open_camera)
        self.pushButton_9.clicked.connect(Form.start_detect)
        self.pushButton_10.clicked.connect(Form.stop_detect)
        self.pushButton_11.clicked.connect(Form.close_camera)

        self.comboBox.setCurrentIndex(1)


        QMetaObject.connectSlotsByName(Form)
    # setupUi

    def retranslateUi(self, Form):
        Form.setWindowTitle(QCoreApplication.translate("Form", u"SMT行为检测AI", None))
        self.label_2.setText(QCoreApplication.translate("Form", u"\u7ad9\u70b9\u7c7b\u578b\u9009\u62e9", None))
        self.comboBox.setItemText(0, QCoreApplication.translate("Form", u"\u6295\u677f\u7ad9-\u7c7b\u578b\u4e00", None))
        self.comboBox.setItemText(1, QCoreApplication.translate("Form", u"\u6295\u677f\u7ad9-\u7c7b\u578b\u4e8c", None))
        self.comboBox.setItemText(2, QCoreApplication.translate("Form", u"Tray\u76d8\u4e0aIC\u7ad9", None))

#if QT_CONFIG(whatsthis)
        self.comboBox.setWhatsThis(QCoreApplication.translate("Form", u"<html><head/><body><p><br/></p></body></html>", None))
#endif // QT_CONFIG(whatsthis)
        self.label_3.setText(QCoreApplication.translate("Form", u"\u5de5\u5e8f\u4f5c\u4e1a\u5217\u8868", None))
        ___qtablewidgetitem = self.tableWidget.horizontalHeaderItem(0)
        ___qtablewidgetitem.setText(QCoreApplication.translate("Form", u"\u6b65\u9aa4", None));
        ___qtablewidgetitem_step = self.tableWidget.horizontalHeaderItem(1)
        ___qtablewidgetitem_step.setText(QCoreApplication.translate("Form", u"TT(\u79d2)", None));
        ___qtablewidgetitem1 = self.tableWidget.verticalHeaderItem(0)
        ___qtablewidgetitem1.setText(QCoreApplication.translate("Form", u"1", None));
        ___qtablewidgetitem2 = self.tableWidget.verticalHeaderItem(1)
        ___qtablewidgetitem2.setText(QCoreApplication.translate("Form", u"2", None));
        ___qtablewidgetitem3 = self.tableWidget.verticalHeaderItem(2)
        ___qtablewidgetitem3.setText(QCoreApplication.translate("Form", u"3", None));
        ___qtablewidgetitem4 = self.tableWidget.verticalHeaderItem(3)
        ___qtablewidgetitem4.setText(QCoreApplication.translate("Form", u"4", None));
        ___qtablewidgetitem5 = self.tableWidget.verticalHeaderItem(4)
        ___qtablewidgetitem5.setText(QCoreApplication.translate("Form", u"5", None));
        ___qtablewidgetitem6 = self.tableWidget.verticalHeaderItem(5)
        ___qtablewidgetitem6.setText(QCoreApplication.translate("Form", u"6", None));
        ___qtablewidgetitem7 = self.tableWidget.verticalHeaderItem(6)
        ___qtablewidgetitem7.setText(QCoreApplication.translate("Form", u"7", None));
        ___qtablewidgetitem8 = self.tableWidget.verticalHeaderItem(7)
        ___qtablewidgetitem8.setText(QCoreApplication.translate("Form", u"8", None));
        ___qtablewidgetitem9 = self.tableWidget.verticalHeaderItem(8)
        ___qtablewidgetitem9.setText(QCoreApplication.translate("Form", u"9", None));
        ___qtablewidgetitem10 = self.tableWidget.verticalHeaderItem(9)
        ___qtablewidgetitem10.setText(QCoreApplication.translate("Form", u"10", None));
        ___qtablewidgetitem11 = self.tableWidget.verticalHeaderItem(10)
        ___qtablewidgetitem11.setText(QCoreApplication.translate("Form", u"11", None));
        ___qtablewidgetitem12 = self.tableWidget.verticalHeaderItem(11)
        ___qtablewidgetitem12.setText(QCoreApplication.translate("Form", u"12", None));
        ___qtablewidgetitem13 = self.tableWidget.verticalHeaderItem(12)
        ___qtablewidgetitem13.setText(QCoreApplication.translate("Form", u"13", None));
        ___qtablewidgetitem14 = self.tableWidget.verticalHeaderItem(13)
        ___qtablewidgetitem14.setText(QCoreApplication.translate("Form", u"14", None));
        ___qtablewidgetitem15 = self.tableWidget.verticalHeaderItem(14)
        ___qtablewidgetitem15.setText(QCoreApplication.translate("Form", u"15", None));
        ___qtablewidgetitem16 = self.tableWidget.verticalHeaderItem(15)
        ___qtablewidgetitem16.setText(QCoreApplication.translate("Form", u"16", None));

        __sortingEnabled = self.tableWidget.isSortingEnabled()
        self.tableWidget.setSortingEnabled(False)
        ___qtablewidgetitem17 = self.tableWidget.item(0, 0)
        ___qtablewidgetitem17.setText(QCoreApplication.translate("Form", u"\u5de5\u4f4d\u5c31\u7eea", None));
        ___qtablewidgetitem18 = self.tableWidget.item(1, 0)
        ___qtablewidgetitem18.setText(QCoreApplication.translate("Form", u"\u80cc\u677f\u5165\u6599", None));
        ___qtablewidgetitem19 = self.tableWidget.item(2, 0)
        ___qtablewidgetitem19.setText(QCoreApplication.translate("Form", u"BL\u6e05\u6d01", None));
        ___qtablewidgetitem20 = self.tableWidget.item(3, 0)
        ___qtablewidgetitem20.setText(QCoreApplication.translate("Form", u"\u6d77\u9a6c\u6cbb\u5177\u542f\u7528", None));
        ___qtablewidgetitem21 = self.tableWidget.item(4, 0)
        ___qtablewidgetitem21.setText(QCoreApplication.translate("Form", u"\u73bb\u7483\u91cd\u5408", None));
        ___qtablewidgetitem22 = self.tableWidget.item(5, 0)
        ___qtablewidgetitem22.setText(QCoreApplication.translate("Form", u"\u5236\u7a0b\u7ed3\u675f", None));
        self.tableWidget.setSortingEnabled(__sortingEnabled)

        # tableWidget_2已被移除，初始化双列表格的时间列
        for row in range(16):
            time_item = self.tableWidget.item(row, 1)
            if time_item:
                time_item.setText(QCoreApplication.translate("Form", u"0.00", None))
                time_item.setTextAlignment(Qt.AlignCenter)

        self.label_6.setText(QCoreApplication.translate("Form", u"Tack Time", None))
        self.pushButton_12.setText("")
        self.label_4.setText(QCoreApplication.translate("Form", u"\u65e5\u5fd7", None))
        self.pushButton_5.setText(QCoreApplication.translate("Form", u"\u76f8\u673a\u72b6\u6001\uff1a\n"
"\u5173\u95ed", None))
        self.pushButton_6.setText(QCoreApplication.translate("Form", u"\u4f5c\u4e1a\u72b6\u6001\uff1a\n"
"\u505c\u6b62", None))
        self.pushButton_7.setText(QCoreApplication.translate("Form", u"\u76ee\u524d\u72b6\u6001\uff1a\n"
"", None))
        self.lineEdit_2.setText("")
        self.label_9.setText("")
        self.pushButton_8.setText(QCoreApplication.translate("Form", u"\u8fde\u63a5\u76f8\u673a", None))
        self.pushButton_9.setText(QCoreApplication.translate("Form", u"\u5f00\u59cb\u68c0\u6d4b", None))
        self.pushButton_10.setText(QCoreApplication.translate("Form", u"\u505c\u6b62\u68c0\u6d4b", None))
        self.pushButton_11.setText(QCoreApplication.translate("Form", u"\u5de5\u5e8f\u91cd\u7f6e", None))
        self.label_5.setText(QCoreApplication.translate("Form", u"Version 26/02/23    Author: \u4f55\u91d1\u4e49     Tel\uff1a722509", None))
    # retranslateUi

